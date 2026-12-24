'use client'

// The public teaser's card, anchored to a city pin: "<City>, <Country>", "<n> upcoming events", and the way in
// ("Sign in to see them" / "Create a free account", both coming back to this place on the signed-in Atlas). Same motion
// as the signed-in pin popup (atlas.css .atlas-pop): it scales in from its tail at the pin, 180 ms ease-out from 0.96
// with a fade, and leaves faster (120 ms); under reduced motion it only fades, and a card closed from the keyboard
// (Escape, or the close button pressed with Enter / Space) goes at once. The position follows the pin on every map
// frame by writing the transform straight to the DOM (no React render per frame).

import * as React from 'react'
import Link from 'next/link'
import { X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import type { AtlasMapHandle } from '@/components/atlas/AtlasMap'
import type { Placements } from '@/lib/atlas/group'
import { placeLabel, teaserSignInHref, teaserSignUpHref } from '@/lib/atlas/teaser'

const fmt = (n: number) => n.toLocaleString('en-GB')

export function AtlasTeaserCard({
  cityKey,
  instant,
  placements,
  handle,
  cardRef,
  onClose,
  onMeasured,
}: {
  cityKey: string | null
  /** closed (or opened) from the keyboard: no animation */
  instant: boolean
  placements: Placements
  handle: AtlasMapHandle | null
  cardRef: React.RefObject<HTMLDivElement | null>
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
  const innerRef = React.useRef<HTMLDivElement>(null)
  const [entered, setEntered] = React.useState<string | null>(null)
  if (!open && entered) setEntered(null)
  const titleId = React.useId()

  // Follow the pin.
  React.useEffect(() => {
    if (!handle || !g) return
    const wrap = wrapRef.current, card = innerRef.current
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
    onMeasured(key, innerRef.current?.offsetHeight ?? 0)
    if (instant) {
      const r = requestAnimationFrame(() => setEntered(key))
      return () => cancelAnimationFrame(r)
    }
    const r = requestAnimationFrame(() => requestAnimationFrame(() => setEntered(key)))
    return () => cancelAnimationFrame(r)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, key])

  const state = open ? (entered === key ? 'open' : 'closed') : 'closing'

  return (
    <div ref={wrapRef} className="atlas-popup-wrap pointer-events-none absolute top-0 left-0 z-[17]" data-open={open ? '' : undefined}>
      {g && (
        <div
          ref={(el) => {
            innerRef.current = el
            cardRef.current = el
          }}
          role="dialog"
          aria-modal="false"
          aria-labelledby={titleId}
          tabIndex={-1}
          inert={!open}
          data-state={state}
          data-instant={instant ? '' : undefined}
          className="atlas-pop pointer-events-auto w-[300px] max-w-[calc(100vw-24px)] rounded-[14px] border border-border bg-surface px-3.5 pt-3 pb-3.5 text-fg shadow-[var(--atlas-shadow-lg)] outline-none"
        >
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0 pt-0.5">
              <h2 id={titleId} className="text-[0.9375rem] leading-snug font-semibold text-fg-strong">
                {placeLabel(g.place.city, g.place.country)}
              </h2>
              <p className="mt-1 type-mono-label text-fg-muted">
                {fmt(g.total)} upcoming {g.total === 1 ? 'event' : 'events'}
              </p>
            </div>
            <button
              type="button"
              onClick={(e) => onClose(e.detail === 0)}
              aria-label="Close"
              className="press -mt-1 -mr-1.5 grid size-11 shrink-0 place-items-center rounded-[9px] text-fg-muted outline-none hover-fine:hover:bg-surface-hover hover-fine:hover:text-fg focus-visible:ring-2 focus-visible:ring-ring pointer-fine:size-8"
            >
              <X className="size-4" aria-hidden />
            </button>
          </div>
          <div className="mt-3 flex flex-col gap-1.5">
            <Button asChild className="w-full pointer-coarse:h-11">
              <Link href={teaserSignInHref(g.place.city, g.place.country)}>{g.total === 1 ? 'Sign in to see it' : 'Sign in to see them'}</Link>
            </Button>
            <Button asChild variant="outline" className="w-full pointer-coarse:h-11">
              <Link href={teaserSignUpHref(g.place.city, g.place.country)}>Create a free account</Link>
            </Button>
          </div>
        </div>
      )}
    </div>
  )
}
