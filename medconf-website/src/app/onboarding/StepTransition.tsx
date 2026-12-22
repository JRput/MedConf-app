'use client'

// Onboarding step motion (KINETIC_PLAN §5.13): the new step slides 16 px in the direction of travel and fades in,
// 240 ms on --ease-out. Going forward it arrives from the right, Back reverses it (from the left). Reduced motion:
// a 150 ms fade, no movement. The first step on screen (dir 0) is never animated. Web Animations API: runs off the
// main thread, leaves no inline styles behind, and nothing is hidden if script fails (content is the default state).
// The parent re-keys this component per step, so the animation runs once per mount.

import * as React from 'react'

/** -1 = moving back, 0 = first view (no motion), 1 = moving forward. */
export type StepDirection = -1 | 0 | 1

export const STEP_SLIDE_PX = 16
export const STEP_MS = 240

/** Pure: the direction of travel between two step numbers. */
export function stepDirection(from: number, to: number): StepDirection {
  return to > from ? 1 : to < from ? -1 : 0
}

export function StepTransition({ dir, children, className }: { dir: StepDirection; children: React.ReactNode; className?: string }) {
  const ref = React.useRef<HTMLDivElement | null>(null)
  const firstDir = React.useRef(dir)

  React.useEffect(() => {
    const el = ref.current
    const d = firstDir.current
    if (!el || d === 0 || typeof el.animate !== 'function') return
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    const ease = getComputedStyle(document.documentElement).getPropertyValue('--ease-out').trim() || 'cubic-bezier(0.23, 1, 0.32, 1)'
    const frames: Keyframe[] = reduced
      ? [{ opacity: 0 }, { opacity: 1 }]
      : [
          { opacity: 0, transform: `translateX(${STEP_SLIDE_PX * d}px)` },
          { opacity: 1, transform: 'translateX(0)' },
        ]
    const anim = el.animate(frames, { duration: reduced ? 150 : STEP_MS, easing: ease })
    return () => anim.cancel()
  }, [])

  return (
    <div ref={ref} className={className}>
      {children}
    </div>
  )
}
