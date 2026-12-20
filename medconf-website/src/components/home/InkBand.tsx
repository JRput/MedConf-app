// src/components/home/InkBand.tsx
//
// "Closing soon" as the page's one ink band (KINETIC_PLAN §5.1): a near-black full-bleed band between cream
// sections, from dakshgajjar.com's cream / ink rhythm. Same anonymous-safe rows as TeaserRows (name, society and
// a RELATIVE deadline only: never the date, fee, CPD or booking link). Rows rise in with a 40 ms stagger the first
// time they are seen; hover (mouse only) tints a row and nudges its arrow 4 px. Server component.

import Link from 'next/link'
import { ArrowRight } from 'lucide-react'
import { GatedLink } from '@/components/auth/GatedLink'
import { Reveal } from '@/components/motion/Reveal'
import type { DeadlineTone } from '@/lib/home-teaser'
import { BigHeading } from './BigHeading'
import s from './ink-band.module.css'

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
  title: string
  note?: string
  link?: { href: string; label: string }
  rows: InkRow[]
}) {
  if (!rows.length) return null
  return (
    <section aria-labelledby="closing-soon" className={s.band}>
      <div className="mx-auto max-w-[1180px] px-4 sm:px-6">
        <div className="max-w-5xl">
          <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
            <BigHeading id="closing-soon" title={title} suffix={note} />
            {link && (
              <GatedLink href={link.href} className={s.link}>
                {link.label}
                <ArrowRight className="size-3.5" aria-hidden />
              </GatedLink>
            )}
          </div>
          <Reveal as="ul" stagger className={s.rows}>
            {rows.map((row) => (
              <li key={row.id}>
                <Link href={`/conferences/${row.id}`} className={s.row}>
                  <span className={s.text}>
                    <span className={s.name}>{row.name}</span>
                    {row.society && <span className={s.sub}>{row.society}</span>}
                  </span>
                  <span className={`${s.chip} ${s[row.tone]}`}>{row.meta}</span>
                  <ArrowRight className={`${s.arrow} size-4`} aria-hidden />
                </Link>
              </li>
            ))}
          </Reveal>
        </div>
      </div>
    </section>
  )
}
