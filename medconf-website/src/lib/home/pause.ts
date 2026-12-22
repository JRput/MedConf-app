// src/lib/home/pause.ts
//
// One switch for every looping motion on the public homepage (WCAG 2.2.2): the route globe, the moving words, the
// How-it-works demo and the live-dot pulse. A tiny external store (no context provider, so server components stay
// server components); the hero's "Pause motion" button is its only writer. It mirrors itself onto <html> as
// `data-home-paused` so pure-CSS loops can pause with a selector. Nothing is stored between visits.

type Listener = () => void

let paused = false
/** Counts page-wide pauses (+1 each time the switch turns on), so a per-band override can belong to one pause. */
let epoch = 0
const listeners = new Set<Listener>()

function mirror(value: boolean) {
  if (typeof document === 'undefined') return
  const root = document.documentElement
  if (value) root.setAttribute('data-home-paused', '')
  else root.removeAttribute('data-home-paused')
}

export const homeMotion = {
  isPaused(): boolean {
    return paused
  },
  setPaused(value: boolean): void {
    if (value === paused) return
    paused = value
    if (value) epoch += 1
    mirror(value)
    listeners.forEach((l) => l())
  },
  epoch(): number {
    return epoch
  },
  subscribe(listener: Listener): () => void {
    listeners.add(listener)
    return () => {
      listeners.delete(listener)
    }
  },
}

/**
 * Is the marquee band paused? Outside a page-wide pause it follows its own button (`own`). During one it is paused
 * unless its own "play" was pressed during THIS pause (`overrideEpoch === epoch`). Resuming the page therefore
 * returns the band to its own state: a band the visitor paused on its own stays paused.
 */
export function marqueePaused(own: boolean, globalPaused: boolean, overrideEpoch: number | null, currentEpoch: number): boolean {
  return globalPaused ? overrideEpoch !== currentEpoch : own
}
