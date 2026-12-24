'use client'

// Phones: the map controls sit just above the bottom bar (totals card + month timeline). The bar's height depends on
// its copy (both counts and the note are shown at every width since F-A8 M1, plus the region line), so it is measured,
// not guessed: `--atlas-bottom` on the page root = the distance from the bottom of the screen to the top of the bar;
// AtlasControls reads it (max-sm only). Nothing is stored; the value lives on the element.

import * as React from 'react'

export function useBottomInset(root: React.RefObject<HTMLElement | null>, bar: React.RefObject<HTMLElement | null>, active: boolean) {
  React.useEffect(() => {
    const r = root.current
    const b = bar.current
    if (!active || !r || !b || typeof ResizeObserver === 'undefined') return
    const set = () => {
      const inset = Math.max(0, Math.round(r.getBoundingClientRect().bottom - b.getBoundingClientRect().top))
      r.style.setProperty('--atlas-bottom', `${inset}px`)
    }
    set()
    const ro = new ResizeObserver(set)
    ro.observe(b)
    ro.observe(r)
    return () => ro.disconnect()
  }, [root, bar, active])
}
