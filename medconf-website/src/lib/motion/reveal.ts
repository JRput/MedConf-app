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

/** Reveal transition length, mirrors `--dur-reveal` in globals.css. */
export const REVEAL_DURATION_MS = 300

/**
 * After this long the reveal classes are removed so the element returns to its own styles
 * (the unlayered `.rv-in` must not keep overriding opacity/transition utilities). Covers the
 * transition, the longest stagger delay and a small margin.
 */
export function revealCleanupDelay(itemCount: number): number {
  return REVEAL_DURATION_MS + staggerIndex(Math.max(0, itemCount - 1)) * STAGGER_STEP_MS + 100
}

/**
 * Fallback for an element that can no longer scroll into view (bottom of a short page):
 * true when the page cannot scroll any further and the element is still below the viewport.
 */
export function unreachableByScroll(
  rectTop: number,
  viewportHeight: number,
  scrollY: number,
  scrollHeight: number
): boolean {
  const atEnd = scrollY + viewportHeight >= scrollHeight - 2
  return atEnd && rectTop >= viewportHeight
}

/** Idle time after mount before the unreachable-element check runs. */
export const REVEAL_FALLBACK_MS = 1500
