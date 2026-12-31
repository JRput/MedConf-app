// src/components/home/InkBand.tsx
//
// "Closing soon" on an ink band (mockup E, from A): the heading and a mono note on the left, the rows on the right.
// Same anonymous-safe rows as before: name, society and a RELATIVE deadline only (never the date, fee, CPD or
// booking link); each row opens the public event teaser. Rows rise in 40 ms apart the first time they are seen;
// hover (mouse only) tints a row. Server component.

import Link from 'next/link'
import { ArrowRight } from 'lucide-react'
import { BrowseTileLink } from '@/components/home/BrowseTileLink'
import { Reveal } from '@/components/motion/Reveal'
import type { DeadlineTone } from '@/lib/home-teaser'
import s from './home.module.css'

export interface InkRow {
  id: number
  name: string
  /** Full society name (already resolved), or null. */
  society: string | null
  /** "closes today" / "closes in 5 days". Never an exact date. */
  meta: string
  tone: DeadlineTone
}

export function InkBand({
  title,
  note,
  link,
  rows,
}: {
  /** The last word is set in the accent colour. */
  title: string
  note?: string
  /** publicHref: where a signed-out visitor goes. */
  link?: { href: string; publicHref: string; label: string }
  rows: InkRow[]
}) {
  if (!rows.length) return null
  const cut = title.lastIndexOf(' ')
  const head = cut > 0 ? title.slice(0, cut + 1) : ''
  const tail = cut > 0 ? title.slice(cut + 1) : title
  return (
    <section aria-labelledby="closing-soon" className={`band-ink ${s.closing}`}>
      <div className={`${s.wrap} ${s.closingIn}`}>
        <div>
          <Reveal as="h2" id="closing-soon" className={`${s.poster} ${s.closingH}`}>
            {head}
            <span className={s.acc}>{tail}</span>
          </Reveal>
          {note && <p className={s.closingNote}>{note}</p>}
          {link && (
            <BrowseTileLink href={link.href} publicHref={link.publicHref} className={s.closingLink}>
              {link.label}
              <ArrowRight aria-hidden="true" />
            </BrowseTileLink>
          )}
        </div>
        <Reveal as="ul" stagger className={s.csList}>
          {rows.map((row) => (
            <li key={row.id}>
              <Link href={`/conferences/${row.id}`} className={s.csRow}>
                <span className={s.csT}>{row.name}</span>
                {row.society && <span className={s.csS}>{row.society}</span>}
                <span className={`${s.csD} ${s[row.tone]}`}>{row.meta}</span>
              </Link>
            </li>
          ))}
        </Reveal>
      </div>
    </section>
  )
}
