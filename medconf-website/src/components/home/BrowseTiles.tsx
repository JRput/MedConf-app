// src/components/home/BrowseTiles.tsx
//
// The quiet tile used by both "Browse by specialty" and "Browse by society".
// Flat surface, one hairline, a real facet count. A tile with a public landing
// page (`publicHref`, UX Brief E §5) is a BrowseTileLink: the public page when
// signed out, the filtered directory when signed in. Any other tile leads into
// the members-only directory as a GatedLink (sign-in gate when signed out).

import { GatedLink } from '@/components/auth/GatedLink'
import { BrowseTileLink } from '@/components/home/BrowseTileLink'

export interface BrowseTile {
  /** Members-only directory view (signed-in visitors). */
  href: string
  /** Public specialty/society page (signed-out visitors), when one exists. */
  publicHref?: string | null
  label: string
  /** Second line — the full society name, or the country. Optional. */
  sub?: string
  count: number
}

const TILE =
  'group flex min-h-[4.25rem] flex-col justify-center gap-0.5 rounded-lg border border-border bg-surface px-3.5 py-3 transition-colors duration-150 outline-none focus-visible:ring-2 focus-visible:ring-ring [@media(hover:hover)_and_(pointer:fine)]:hover:border-border-strong [@media(hover:hover)_and_(pointer:fine)]:hover:bg-surface-hover'

export function BrowseTiles({ tiles, columns = 4 }: { tiles: BrowseTile[]; columns?: 3 | 4 }) {
  return (
    <div
      className={
        columns === 3
          ? 'grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3'
          : 'grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4'
      }
    >
      {tiles.map((tile) => {
        const body = (
          <>
          <div className="flex items-baseline justify-between gap-3">
            <span className="text-[0.9375rem] font-medium leading-snug text-fg-strong">{tile.label}</span>
            <span className="type-numeric shrink-0 text-[0.8125rem] text-fg-subtle">
              {tile.count}
              <span className="sr-only"> events</span>
            </span>
          </div>
          {tile.sub && <span className="truncate text-[0.8125rem] text-fg-muted">{tile.sub}</span>}
          </>
        )
        return tile.publicHref ? (
          <BrowseTileLink key={tile.href} href={tile.href} publicHref={tile.publicHref} className={TILE}>
            {body}
          </BrowseTileLink>
        ) : (
          <GatedLink key={tile.href} href={tile.href} className={TILE}>
            {body}
          </GatedLink>
        )
      })}
    </div>
  )
}
