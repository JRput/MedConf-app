// src/components/auth/BlurOverlay.tsx
//
// The blurred "rest of the list" frame shared by the homepage's this-month teaser (TeaserBlur) and the public
// landing pages' teaser (landing/LandingTeaser): rows blurred (6px), faded toward the bottom, hidden from
// assistive tech and from focus (aria-hidden + inert), unselectable, with a card centred over them. Blur is
// presentation, not protection: whatever is passed as `children` is in the HTML. Server-safe (no hooks).

export function BlurOverlay({
  children,
  card,
  cardHidden = false,
}: {
  children: React.ReactNode
  card: React.ReactNode
  /** While the session lookup is pending the card is hidden (not removed), so layout does not move. */
  cardHidden?: boolean
}) {
  return (
    <div className="relative min-h-[26rem]">
      <div
        aria-hidden="true"
        inert
        className="pointer-events-none select-none [filter:blur(6px)] [mask-image:linear-gradient(to_bottom,black_0%,black_25%,transparent_100%)] [-webkit-mask-image:linear-gradient(to_bottom,black_0%,black_25%,transparent_100%)]"
      >
        {children}
      </div>
      <div className={`absolute inset-0 flex items-center justify-center px-2${cardHidden ? ' invisible' : ''}`}>{card}</div>
    </div>
  )
}
