// The totals card's two counting lines and the note that explains them, shared by the signed-in Atlas
// (AtlasBottomBar.tsx) and the public teaser (AtlasTeaserParts.tsx). No hooks and no 'use client', so the teaser's
// server-rendered parts can import it too (F-A8 M1: the owner keeps the note and shows both numbers).

const fmt = (n: number) => n.toLocaleString('en-GB')
const plural = (n: number, one: string, many = `${one}s`) => `${fmt(n)} ${n === 1 ? one : many}`

/** "1,192 events · 1,453 place listings" and "333 places · 52 countries" (shared with the teaser's card). */
export function TotalsLines({ events, listings, places, countries }: { events: number; listings: number; places: number; countries: number }) {
  return (
    <>
      <p className="type-mono-label text-fg max-sm:text-[0.625rem]">
        <b className="font-semibold">{plural(events, 'event')}</b> · {plural(listings, 'place listing')}
      </p>
      <p className="type-mono-label mt-0.5 text-fg-muted max-sm:text-[0.625rem]">
        {plural(places, 'place')} · {plural(countries, 'country', 'countries')}
      </p>
    </>
  )
}

export const PIN_NOTE = 'Pin numbers count events per place. Courses running in several towns appear at each.'
