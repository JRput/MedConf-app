'use client'

// Teaser polish around the (unchanged) LockedPanel: its rows shimmer once, the first time the panel is in view
// (an opacity dip that sweeps down the list), and the lock icon nudges on hover (real pointers only).
// Pure enhancement: nothing is hidden before it runs, nothing is added to the markup, and it does nothing under
// reduced motion. Uses the Web Animations API so there are no new CSS rules.

import { useEffect, useRef } from 'react'

// The site's --ease-out token, read from the root (the literal is only a fallback for an environment without it).
function easeOut(): string {
  return getComputedStyle(document.documentElement).getPropertyValue('--ease-out').trim() || 'cubic-bezier(0.23, 1, 0.32, 1)'
}

export function LockedPanelFx({ children }: { children: React.ReactNode }) {
  const ref = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    const root = ref.current
    if (!root || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const cleanups: Array<() => void> = []
    const EASE_OUT = easeOut()

    // First view: shimmer the rows once.
    const rows = Array.from(root.querySelectorAll<HTMLElement>('li'))
    if (rows.length > 0 && typeof IntersectionObserver !== 'undefined') {
      const io = new IntersectionObserver(
        (entries) => {
          if (!entries.some((e) => e.isIntersecting)) return
          io.disconnect()
          rows.forEach((row, i) => {
            row.animate([{ opacity: 1 }, { opacity: 0.35, offset: 0.35 }, { opacity: 1 }], {
              duration: 700,
              delay: Math.min(i, 6) * 70,
              easing: EASE_OUT,
              fill: 'backwards',
            })
          })
        },
        { threshold: 0.5 },
      )
      io.observe(root)
      cleanups.push(() => io.disconnect())
    }

    // Hover (mouse / trackpad only): the lock icon nudges.
    const fine = window.matchMedia('(hover: hover) and (pointer: fine)')
    const lock = root.querySelector<SVGElement>('svg')
    if (lock && fine.matches) {
      const nudge = () =>
        lock.animate(
          [{ transform: 'none' }, { transform: 'translateY(-1.5px) rotate(-8deg)', offset: 0.45 }, { transform: 'none' }],
          { duration: 260, easing: EASE_OUT },
        )
      root.addEventListener('mouseenter', nudge)
      cleanups.push(() => root.removeEventListener('mouseenter', nudge))
    }

    return () => cleanups.forEach((c) => c())
  }, [])

  return <div ref={ref}>{children}</div>
}
