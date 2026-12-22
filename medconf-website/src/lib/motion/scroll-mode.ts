// Pure decision logic for smooth scrolling (Lenis). Kept free of React/DOM so it is unit-tested.
//
// Owner decision (KINETIC_PLAN §9.3): full smooth scroll on public pages, mild everywhere
// else, off under "reduce motion" and on touch devices (native momentum is better there).

export type ScrollMode = 'strong' | 'mild'

/** Lenis `lerp` per mode: lower = floatier. */
export const SCROLL_LERP: Record<ScrollMode, number> = {
  strong: 0.09,
  mild: 0.2,
}

const LEGAL_PATHS = new Set(['/privacy', '/terms', '/cookies'])

/** Strip any query/hash and a trailing slash so `/terms/` and `/terms?x=1` match. */
function normalise(pathname: string): string {
  const bare = pathname.split(/[?#]/, 1)[0] || '/'
  return bare.length > 1 ? bare.replace(/\/+$/, '') || '/' : bare
}

/**
 * Public pages get STRONG smoothing: "/" while signed out, /specialties/*, a single
 * society page /societies/<code> (the /societies list itself is sign-in gated, so MILD),
 * and the legal pages. Everything else is MILD.
 */
export function scrollModeFor(pathname: string, signedIn: boolean): ScrollMode {
  const p = normalise(pathname)
  if (p === '/') return signedIn ? 'mild' : 'strong'
  if (LEGAL_PATHS.has(p)) return 'strong'
  if (p.startsWith('/specialties/') && p.length > '/specialties/'.length) return 'strong'
  if (p.startsWith('/societies/') && p.length > '/societies/'.length) return 'strong'
  return 'mild'
}

/** Smooth scroll is OFF for reduced motion and for touch-first devices. */
export function smoothScrollEnabled(env: { reducedMotion: boolean; coarsePointer: boolean }): boolean {
  return !env.reducedMotion && !env.coarsePointer
}

/**
 * Nodes Lenis must leave to the browser: anything explicitly marked, plus the Radix
 * surfaces that scroll internally (menus, dialogs, sheets, listboxes, popovers).
 */
export const LENIS_PREVENT_SELECTOR = [
  '[data-lenis-prevent]',
  '[role="dialog"]',
  '[role="alertdialog"]',
  '[role="menu"]',
  '[role="listbox"]',
  '[data-radix-popper-content-wrapper]',
  '[data-radix-scroll-area-viewport]',
  '[cmdk-list]',
].join(',')

/**
 * Lenis constructor options, kept pure so the load-bearing flags are unit-tested.
 *  - allowNestedScroll: wheel events over any nested scroller (filter lists, the calendar
 *    panel, textareas) scroll that element natively instead of being swallowed (lenis 1.3.x
 *    defaults to false).
 *  - stopInertiaOnNavigate: a link click halts any glide in progress.
 *  - anchors: false  -> anchors / scrollIntoView stay native.
 */
export function lenisOptions(mode: ScrollMode) {
  return {
    autoRaf: true,
    lerp: SCROLL_LERP[mode],
    smoothWheel: true,
    anchors: false,
    allowNestedScroll: true,
    stopInertiaOnNavigate: true,
    // Lenis already walks the event path node by node, so `matches` (not `closest`) is enough.
    prevent: (node: Element) => !!node.matches?.(LENIS_PREVENT_SELECTOR),
  }
}
