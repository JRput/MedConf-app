// src/components/home/HomeHero.tsx
//
// Hero of the public homepage, mockup E (owner-approved 21 Dec 2026): an uppercase poster headline (Barlow
// Condensed) with "one click" in the accent colour, a <=20-word subline built from the page's real counts, two CTAs
// (create an account; jump to the specialty tiles), the graticule backdrop, the route globe (client island, loaded
// after first paint) and the corner status chips with the page's one "Pause motion" control.
//
// No search box: searching needs an account (owner, 21 Dec). The text is on screen at load, so it does not animate
// in (KINETIC_BUILD_RULES); the globe is the hero's motion. Server component; HeroGlobe, JumpLink and
// PauseMotionButton are the client islands. Only counts reach this component: nothing gated.

import * as React from 'react'
import Link from 'next/link'
import { ArrowRight } from 'lucide-react'
import { signUpHref } from '@/lib/auth/urls'
import { HOME_HEADLINE, heroStatusChips, heroSubline, parseHeadline } from '@/lib/home/hero'
import { GLOBE_HUB, globeCaption, globeTitle, type GlobeSelection } from '@/lib/home/globe'
import { Graticule } from './Graticule'
import { HeroGlobe } from './HeroGlobe'
import { JumpLink } from './JumpLink'
import { PauseMotionButton } from './PauseMotionButton'
import s from './home.module.css'

export function HomeHero({
  eventCount,
  societyCount,
  globe,
  browseTargetId,
}: {
  eventCount: number
  societyCount: number
  globe: GlobeSelection
  /** id of the specialty tiles section the secondary CTA jumps to. */
  browseTargetId: string
}) {
  const chips = heroStatusChips(eventCount, societyCount)
  return (
    <section className={s.hero} aria-labelledby="home-hl">
      <div className={`${s.wrap} ${s.heroGrid}`}>
        <div className={s.heroCopy}>
          <h1 id="home-hl" className={`${s.poster} ${s.hl}`}>
            {parseHeadline(HOME_HEADLINE).map((part, i) =>
              part.accent ? (
                <span key={i} className={s.acc}>
                  {part.text}
                </span>
              ) : (
                <React.Fragment key={i}>{part.text}</React.Fragment>
              )
            )}
          </h1>
          <p className={s.sub}>{heroSubline(eventCount, societyCount)}</p>
          <div className={s.ctas}>
            <Link className={s.btn} href={signUpHref()}>
              Create a free account
              <ArrowRight aria-hidden="true" />
            </Link>
            <JumpLink className={s.btnOut} targetId={browseTargetId}>
              Browse by specialty
            </JumpLink>
          </div>
        </div>
        <div className={s.heroVis}>
          <Graticule className={s.grat} />
          <HeroGlobe hub={GLOBE_HUB} places={globe.places} title={globeTitle(globe)} caption={globeCaption(globe)} />
        </div>
      </div>
      <div className={`${s.wrap} ${s.meta}`}>
        <ul className={s.chips} aria-label="Directory status">
          <li className={s.live}>
            <span className={s.dot} aria-hidden="true" />
            {chips.live}
          </li>
          <li>{chips.fresh}</li>
          <li>{chips.societies}</li>
        </ul>
        <PauseMotionButton />
      </div>
    </section>
  )
}

