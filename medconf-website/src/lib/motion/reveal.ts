// Pure helpers behind <Reveal>. No DOM access, so they are unit-tested.

/** Max items that get distinct stagger steps; later items share the last step. */
export const STAGGER_MAX = 6
export const STAGGER_STEP_MS = 40

/** Stagger slot for the nth child (0-based), capped so long lists don't drag. */
export function staggerIndex(i: number): number {
  if (!Number.isFinite(i) || i < 0) return 0
  return Math.min(Math.floor(i), STAGGER_MAX - 1)
}

/**
 * Hide-until-revealed applies ONLY to elements that start below the fold. Anything
 * whose top edge is already inside the viewport at mount stays visible, untouched.
 */
export function startsBelowFold(rectTop: number, viewportHeight: number): boolean {
  return rectTop >= viewportHeight
}
