// The public teaser's chrome, in the signed-in Atlas's visual language (same surfaces, radii, shadow and type): the top
// bar (logo, one plain line, Sign in + Create account), the totals card, and the calm "map isn't available" state.
// No hooks, so the unavailable state also renders on the server when atlas_preview() fails. Only counts reach here.

import './atlas.css'
import Link from 'next/link'
import { Logo } from '@/components/brand/Logo'
import { Button } from '@/components/ui/button'
import { SITE_NAME } from '@/lib/site'
import type { TeaserTotals } from '@/lib/atlas/teaser'
import { PIN_NOTE, TotalsLines } from '@/components/atlas/AtlasTotalsLines'

const fmt = (n: number) => n.toLocaleString('en-GB')

export const TEASER_LINE = 'Every upcoming medical event on one globe'

export function AtlasTeaserTopBar({ signInHref, signUpHref }: { signInHref: string; signUpHref: string }) {
  return (
    <header className="absolute inset-x-2 top-2 z-20 flex items-center gap-1.5 rounded-[14px] border border-border bg-surface p-1.5 shadow-[var(--atlas-shadow)] sm:inset-x-3 sm:top-3 sm:gap-2 sm:py-[7px] sm:pr-2 sm:pl-3.5">
      {/* No prefetch: the teaser's network traffic stays places-and-counts only (the homepage payload lists events). */}
      <Link
        href="/"
        prefetch={false}
        aria-label={`${SITE_NAME} home`}
        // Below 360 px the wordmark gives way (the MC mark stays) so both buttons fit down to 320 px (F-ATLAS-P2 #10).
        className="flex min-h-9 shrink-0 items-center rounded-md px-1 outline-none focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:min-h-11 max-[359px]:[&_.logo-word]:hidden"
      >
        <Logo size="sm" />
      </Link>
      <span className="hidden rounded-full border border-border px-2 py-1 font-mono text-[11px] tracking-[0.06em] text-fg-muted uppercase lg:inline">
        Atlas
      </span>
      <span aria-hidden className="mx-1 hidden h-[26px] w-px shrink-0 bg-border md:block" />
      <h1 className="min-w-0 truncate text-sm text-fg-muted max-md:sr-only">{TEASER_LINE}</h1>
      <div className="ml-auto flex shrink-0 items-center gap-1.5">
        <Button asChild variant="ghost" className="pointer-coarse:h-11">
          <Link href={signInHref}>Sign in</Link>
        </Button>
        <Button asChild className="pointer-coarse:h-11">
          <Link href={signUpHref}>
            <span className="sm:hidden">Create account</span>
            <span className="max-sm:hidden">Create a free account</span>
          </Link>
        </Button>
      </div>
    </header>
  )
}

export function AtlasTeaserTotals({ totals }: { totals: TeaserTotals }) {
  return (
    <section
      aria-label="Totals"
      className="max-w-[340px] rounded-[14px] border border-border bg-surface px-3.5 py-3 shadow-[var(--atlas-shadow)] max-sm:max-w-none max-sm:px-3 max-sm:py-2"
    >
      <TotalsLines events={totals.events} listings={totals.listings} places={totals.places} countries={totals.countries} />
      {(totals.online > 0 || totals.unplaced > 0) && (
        <p className="mt-1 flex flex-wrap gap-x-4 text-[0.8125rem] text-fg-muted">
          {totals.online > 0 && <span className="font-medium">+{fmt(totals.online)} online</span>}
          {totals.unplaced > 0 && <span>{fmt(totals.unplaced)} without a place yet</span>}
        </p>
      )}
      <p className="mt-2 border-t border-border pt-2 text-[0.75rem] text-fg-muted">
        Sign in to open any place and see its events, dates, fees and CPD.
      </p>
      <p className="mt-1 text-[0.6875rem] leading-snug text-pretty text-fg-muted">{PIN_NOTE}</p>
    </section>
  )
}

/** The calm fallback: no map, no data, the way in. `reason` picks the sentence. */
export function AtlasTeaserUnavailable({
  signInHref,
  signUpHref,
  reason = 'unavailable',
  onRetry,
}: {
  signInHref: string
  signUpHref: string
  reason?: 'unavailable' | 'unsupported'
  onRetry?: () => void
}) {
  return (
    <div className="absolute inset-0 z-30 grid place-items-center bg-bg px-6 pt-24">
      <div className="max-w-sm text-center" role="status">
        <Logo size="md" wordmark={false} className="mx-auto" />
        <h2 className="mt-4 text-lg font-semibold">{reason === 'unsupported' ? 'This browser cannot show the map' : "The map isn't available right now"}</h2>
        <p className="mt-2 text-sm text-fg-muted">
          {reason === 'unsupported'
            ? 'The Atlas needs WebGL graphics, which are switched off or not available here. Sign in to browse every event in the directory.'
            : 'Please try again in a little while. Signed-in members can browse every event in the directory.'}
        </p>
        <div className="mt-5 flex flex-wrap justify-center gap-2">
          {onRetry && (
            <Button variant="outline" onClick={onRetry} className="pointer-coarse:h-11">
              Try again
            </Button>
          )}
          <Button asChild className="pointer-coarse:h-11">
            <Link href={signInHref}>Sign in</Link>
          </Button>
          <Button asChild variant="outline" className="pointer-coarse:h-11">
            <Link href={signUpHref}>Create a free account</Link>
          </Button>
        </div>
      </div>
    </div>
  )
}
