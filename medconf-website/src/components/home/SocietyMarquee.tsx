// src/components/home/SocietyMarquee.tsx
//
// A slow strip of society names with their event counts (KINETIC_PLAN §5.1, from nitehawk.co's logo marquee):
// it shows the breadth of the directory in one glance. Pure CSS (society-marquee.module.css): no client JS.
// Names and counts are the page's own landing totals (public numbers already shown on the tiles). The second
// copy is aria-hidden, so assistive tech reads the list once. Pauses on hover and focus-within; static under
// reduced motion. One marquee per page.

import s from './society-marquee.module.css'

export interface MarqueeItem {
  /** Short society code, e.g. "RCGP". */
  code: string
  count: number
}

/** Fewer than this and a loop would show gaps on a wide screen, so the strip is not rendered. */
export const MARQUEE_MIN_ITEMS = 8

export function SocietyMarquee({ items, societyCount }: { items: MarqueeItem[]; societyCount: number }) {
  if (items.length < MARQUEE_MIN_ITEMS) return null
  const list = items.map((item) => (
    <li key={item.code} className={s.item}>
      <span className={s.code}>{item.code}</span>
      <span className={s.count}>
        {item.count.toLocaleString('en-GB')}
        <span className="sr-only"> events</span>
      </span>
    </li>
  ))
  return (
    <section aria-label={`Some of the ${societyCount.toLocaleString('en-GB')} societies listed, with their number of upcoming events`} className={s.root}>
      <div className={s.track}>
        <ul className={s.group}>{list}</ul>
        <ul className={s.group} aria-hidden>
          {items.map((item) => (
            <li key={item.code} className={s.item}>
              <span className={s.code}>{item.code}</span>
              <span className={s.count}>{item.count.toLocaleString('en-GB')}</span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  )
}
