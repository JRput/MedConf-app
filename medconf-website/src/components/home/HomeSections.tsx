// src/components/home/HomeSections.tsx
//
// The quieter bands of the public homepage (mockup E): "This month" (the existing teaser rows + the sign-in blur,
// in a card), the browse section and the closing call to action. Server components; the teaser keeps its gate
// behaviour (TeaserBlur), the tiles keep theirs (BrowseTiles).

import Link from 'next/link'
import { ArrowRight } from 'lucide-react'
import { GatedLink } from '@/components/auth/GatedLink'
import { TeaserBlur } from '@/components/auth/TeaserBlur'
import { Reveal } from '@/components/motion/Reveal'
import { signUpHref } from '@/lib/auth/urls'
import { BrowseTiles, type BrowseTile } from './BrowseTiles'
import { TeaserRows, type TeaserRow } from './TeaserRows'
import s from './home.module.css'

export function MonthTeaser({ visible, blurred, total }: { visible: TeaserRow[]; blurred: TeaserRow[]; total: number }) {
  if (!visible.length) return null
  return (
    <section className={s.month} aria-labelledby="m-h">
      <div className={s.wrap}>
        <Reveal className={s.monthCard}>
          <div className={s.monthHead}>
            <h2 id="m-h">This month</h2>
            <span className={s.monthMeta}>
              <span>{total.toLocaleString('en-GB')} events</span>
              <GatedLink href="/conferences?datePreset=this-month" className={s.closingLink} style={{ marginTop: 0 }}>
                All this month
                <ArrowRight aria-hidden="true" />
              </GatedLink>
            </span>
          </div>
          <div className={s.monthBody}>
            <TeaserRows rows={visible} />
            {blurred.length > 0 && (
              <div className="mt-2.5">
                <TeaserBlur total={total} next="/conferences?datePreset=this-month">
                  <TeaserRows rows={blurred} />
                </TeaserBlur>
              </div>
            )}
          </div>
        </Reveal>
      </div>
    </section>
  )
}

export function BrowseSection({ id, specialties, societies }: { id: string; specialties: BrowseTile[]; societies: BrowseTile[] }) {
  if (!specialties.length && !societies.length) return null
  return (
    // The hero's "Browse by specialty" jumps here (focus moves to the section, so it is focusable by script only).
    <section id={id} tabIndex={-1} className={`${s.sec} ${s.browseSec}`} aria-labelledby="b-h" style={{ paddingTop: 'clamp(24px, 4vw, 48px)' }}>
      <div className={s.wrap}>
        <Reveal as="h2" id="b-h" className={`${s.poster} ${s.h2}`}>
          Browse by <span className={s.acc}>specialty</span>
        </Reveal>
        {specialties.length > 0 && (
          <div className="mt-[clamp(32px,4vw,52px)]">
            <BrowseTiles tiles={specialties} />
            <SeeAll href="/conferences">See all specialties</SeeAll>
          </div>
        )}
        {societies.length > 0 && (
          <>
            <Reveal as="h3" className={s.browseH3}>
              Or by society
            </Reveal>
            <div className="mt-5">
              <BrowseTiles tiles={societies} variant="society" />
              <SeeAll href="/societies">See all societies</SeeAll>
            </div>
          </>
        )}
      </div>
    </section>
  )
}

/** /conferences and /societies are browse pages signed out and the members' lists signed in: a plain link fits both. */
function SeeAll({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <Link href={href} className={s.closingLink}>
      {children}
      <ArrowRight aria-hidden="true" />
    </Link>
  )
}

export function FinalCta() {
  return (
    <section className={`band-ink ${s.final}`} aria-labelledby="f-h">
      <div className={`${s.wrap} ${s.finalIn}`}>
        <Reveal as="h2" id="f-h" className={`${s.poster} ${s.finalH}`}>
          Your next congress is <span className={s.acc}>already here.</span>
        </Reveal>
        <Link className={s.btn} href={signUpHref()}>
          Create a free account
          <ArrowRight aria-hidden="true" />
        </Link>
      </div>
    </section>
  )
}
