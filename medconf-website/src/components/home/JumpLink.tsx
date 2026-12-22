'use client'

// src/components/home/JumpLink.tsx
//
// An in-page link ("Browse by specialty" -> the specialty tiles). Without scripts it is a plain #anchor. With
// scripts it stops any smooth-scroll glide first (stopSmoothScroll, so Lenis cannot fight the jump), scrolls the
// target into view (smoothly unless reduced motion) and moves focus there for keyboard and screen-reader users.

import * as React from 'react'
import { stopSmoothScroll } from '@/components/motion/SmoothScroll'

export function JumpLink({ targetId, className, children }: { targetId: string; className?: string; children: React.ReactNode }) {
  return (
    <a
      href={`#${targetId}`}
      className={className}
      onClick={(e) => {
        const target = document.getElementById(targetId)
        if (!target || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
        e.preventDefault()
        stopSmoothScroll()
        const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
        target.scrollIntoView({ block: 'start', behavior: reduced ? 'auto' : 'smooth' })
        target.focus({ preventScroll: true })
      }}
    >
      {children}
    </a>
  )
}
