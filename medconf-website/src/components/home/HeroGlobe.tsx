'use client'

// src/components/home/HeroGlobe.tsx
//
// The hero's one moving centrepiece: the teal dotted route globe (RouteGlobe), loaded as its own chunk after the
// first paint (next/dynamic, ssr: false), so the hero's HTML, headline and CTAs never wait for it. Server HTML and
// no-JS: a plain ring with the caption (the caption stays as the text alternative, visually hidden, once scripts
// run). The places are the representative example set (lib/home/globe.ts) and the title says so.

import dynamic from 'next/dynamic'
import type { GlobePlace } from '@/lib/home/globe'
import s from './home.module.css'

const RouteGlobe = dynamic(() => import('./RouteGlobe'), { ssr: false, loading: () => null })

export function HeroGlobe({
  hub,
  places,
  title,
  caption,
}: {
  hub: GlobePlace
  places: GlobePlace[]
  title: string
  caption: string
}) {
  return (
    <figure className={s.globe}>
      <span className={s.gtitle} aria-hidden="true">
        {title}
      </span>
      <span className={s.ring} aria-hidden="true" />
      <RouteGlobe hub={hub} places={places} />
      <figcaption className={s.gcap}>{caption}</figcaption>
    </figure>
  )
}
