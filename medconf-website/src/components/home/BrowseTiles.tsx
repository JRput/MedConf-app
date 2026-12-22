// src/components/home/BrowseTiles.tsx
//
// The browse tiles used by "Browse by specialty" and "Or by society" (mockup E). Flat surface, one hairline, a
// real count. Specialty tiles: name on top, count + arrow at the foot. Society tiles: the code in poster type with
// its count. A tile with a public landing page (`publicHref`, UX Brief E §5) is a BrowseTileLink: the public page
// when signed out, the filtered directory when signed in. Any other tile leads into the members-only directory as a
// GatedLink (sign-in gate when signed out). Hover lifts 3 px (mouse only, motion allowed); press scales to 0.97.

import { ArrowUpRight } from 'lucide-react'
import { GatedLink } from '@/components/auth/GatedLink'
import { BrowseTileLink } from '@/components/home/BrowseTileLink'
import { Reveal } from '@/components/motion/Reveal'

export interface BrowseTile {
  /** Members-only directory view (signed-in visitors). */
  href: string
  /** Public specialty/society page (signed-out visitors), when one exists. */
  publicHref?: string | null
  label: string
  /** Second line: the full society name, or the country. Optional. */
  sub?: string
  count: number
}

const BASE =
  'press group flex h-full rounded-[16px] border border-border outline-none focus-visible:ring-2 focus-visible:ring-ring motion-safe:hover-fine:hover:-translate-y-[3px] hover-fine:hover:border-brand-border'

const TILE = `${BASE} min-h-[124px] flex-col justify-between gap-7 bg-surface p-4 sm:min-h-[150px] sm:p-5`
const SOC = `${BASE} min-h-16 items-baseline justify-between gap-2 px-[18px] py-4 hover-fine:hover:bg-surface`

export function BrowseTiles({ tiles, variant = 'specialty' }: { tiles: BrowseTile[]; variant?: 'specialty' | 'society' }) {
  const society = variant === 'society'
  return (
    // Tiles rise in 40 ms apart the first time the grid is scrolled into view (Reveal stagger, once).
    <Reveal
      as="ul"
      stagger
      className={
        society
          ? 'grid grid-cols-2 gap-2.5 sm:grid-cols-4 xl:grid-cols-6'
          : 'grid grid-cols-2 gap-2.5 lg:grid-cols-4 lg:gap-3'
      }
    >
      {tiles.map((tile) => {
        const body = society ? (
          <>
            <span className="font-poster text-[29.8px] leading-none font-bold tracking-[-0.008em] text-fg-strong">
              {tile.label}
              {tile.sub && <span className="sr-only"> ({tile.sub})</span>}
            </span>
            <span className="type-numeric text-[0.75rem] text-fg-muted">
              {tile.count}
              <span className="sr-only"> events</span>
            </span>
          </>
        ) : (
          <>
            <span className="max-w-[16ch] text-[1rem] leading-[1.25] font-semibold tracking-[-0.01em] text-fg-strong sm:text-[1.125rem]">
              {tile.label}
            </span>
            <span className="flex items-center justify-between text-[0.8125rem] text-fg-muted">
              <span className="type-numeric">
                {tile.count}
                <span> events</span>
              </span>
              <ArrowUpRight
                className="size-[18px] text-brand-text transition-transform duration-200 ease-[var(--ease-out)] motion-safe:hover-fine:group-hover:translate-x-[3px] motion-safe:hover-fine:group-hover:-translate-y-[3px]"
                aria-hidden
              />
            </span>
          </>
        )
        const cls = society ? SOC : TILE
        // Each tile sits in its own <li>: Reveal staggers the items, so its long-lived reveal transition never sits
        // on the link itself (it would delay the link's press and hover transitions).
        return (
          <li key={tile.href}>
            {tile.publicHref ? (
              <BrowseTileLink href={tile.href} publicHref={tile.publicHref} className={cls}>
                {body}
              </BrowseTileLink>
            ) : (
              <GatedLink href={tile.href} className={cls} title={tile.sub}>
                {body}
              </GatedLink>
            )}
          </li>
        )
      })}
    </Reveal>
  )
}
