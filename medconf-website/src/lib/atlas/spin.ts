// When the idle spin may run (pure; F-ATLAS finding 5). The spin's animation frame loop runs ONLY while spinning:
// a blocked spin stops the loop and waits for an event that can unblock it (the map going idle or settling, the tab
// coming back, hover or selection ending, a panel closing); a spin that is only waiting for the pause after the last
// touch sleeps on one timer instead of polling every frame.

export type SpinPlan = { run: true } | { run: false; wait: number | null }

/**
 * @param blocked something stops the spin outright (not revealed yet, reduced motion, hidden tab, hover, selection,
 *   a panel / popup / Near me open, zoomed in past the spin zoom, the camera moving)
 * @param msSinceUser time since the last touch, drag, wheel or keypress
 * @param resumeMs pause after the last touch
 */
export function spinPlan(blocked: boolean, msSinceUser: number, resumeMs: number): SpinPlan {
  if (blocked) return { run: false, wait: null }
  if (msSinceUser <= resumeMs) return { run: false, wait: Math.ceil(resumeMs - msSinceUser) + 16 }
  return { run: true }
}
