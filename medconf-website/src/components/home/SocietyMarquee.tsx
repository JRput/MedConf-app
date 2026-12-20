'use client'

// src/components/home/SocietyMarquee.tsx
//
// A slow strip of society names with their event counts (KINETIC_PLAN §5.1, from nitehawk.co's logo marquee):
// it shows the breadth of the directory in one glance. The motion is pure CSS (society-marquee.module.css); this
// client island only holds the pause/play state (WCAG 2.2.2: moving content that starts on its own and lasts
// more than five seconds needs a way to pause it, for keyboard and touch users too). The list is still rendered
// on the server, so the names are in the HTML without JavaScript. Names and counts are the page's own landing
// totals (public numbers already shown on the tiles). Every copy after the first is aria-hidden, so assistive
// tech reads the list once. Pauses on hover; static under reduced motion (the toggle is hidden there). One
// marquee per page.

import * as React from 'react'
import { Pause, Play } from 'lucide-react'
import s from './society-marquee.module.css'

export interface MarqueeItem {
  /** Short society code, e.g. "RCGP". */
  code: string
  count: number
}

/** Fewer than this and a loop would show gaps on a wide screen, so the strip is not rendered. */
export const MARQUEE_MIN_ITEMS = 8

/** One copy of the list should be at least ~2600 px wide (an item is ~130 px with its gap): this many items. */
export const MARQUEE_COPY_MIN_ITEMS = 20

/** How many times the list repeats inside one copy so the copy fills a very wide screen. */
export function marqueeRepeats(itemCount: number): number {
  return itemCount <= 0 ? 1 : Math.max(1, Math.ceil(MARQUEE_COPY_MIN_ITEMS / itemCount))
}

export function SocietyMarquee({ items, societyCount }: { items: MarqueeItem[]; societyCount: number }) {
  const [paused, setPaused] = React.useState(false)
  if (items.length < MARQUEE_MIN_ITEMS) return null

  const repeats = marqueeRepeats(items.length)
  const renderItems = (rep: number, withSrOnly: boolean) =>
    items.map((item) => (
      <li key={`${rep}-${item.code}`} className={s.item} aria-hidden={rep > 0 || !withSrOnly ? true : undefined}>
        <span className={s.code}>{item.code}</span>
        <span className={s.count}>
          {item.count.toLocaleString('en-GB')}
          {withSrOnly && rep === 0 && <span className="sr-only"> events</span>}
        </span>
      </li>
    ))
  const copy = (withSrOnly: boolean) => Array.from({ length: repeats }, (_, rep) => renderItems(rep, withSrOnly))

  return (
    <section
      aria-label={`Some of the ${societyCount.toLocaleString('en-GB')} societies listed, with their number of upcoming events`}
      className={s.wrap}
    >
      <div className={s.root}>
        <div
          className={s.track}
          data-paused={paused ? 'true' : undefined}
          // Keeps the pace per item the same however many times the list repeats.
          style={{ '--marquee-duration': `${60 * repeats}s` } as React.CSSProperties}
        >
          <ul className={s.group}>{copy(true)}</ul>
          <ul className={s.group} aria-hidden>
            {copy(false)}
          </ul>
        </div>
      </div>
      <button
        type="button"
        aria-pressed={paused}
        aria-label="Pause the scrolling list of societies"
        onClick={() => setPaused((p) => !p)}
        className={`${s.toggle} press`}
      >
        {paused ? <Play className="size-4" strokeWidth={1.75} aria-hidden /> : <Pause className="size-4" strokeWidth={1.75} aria-hidden />}
      </button>
    </section>
  )
}
