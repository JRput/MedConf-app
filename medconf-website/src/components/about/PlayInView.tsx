'use client'
// src/components/about/PlayInView.tsx
//
// Starts the desk's one-time movement when the picture is on screen (on a phone it sits below the buttons). Without
// scripts the movement simply plays on load; see desk.module.css.

import { useEffect, useRef, useState, type ReactNode } from 'react'

export function PlayInView({ className, children }: { className?: string; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null)
  const [play, setPlay] = useState(false)

  useEffect(() => {
    const el = ref.current
    if (!el) return
    const io = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return
        setPlay(true)
        io.disconnect()
      },
      { threshold: 0.5 }
    )
    io.observe(el)
    return () => io.disconnect()
  }, [])

  return (
    <div ref={ref} className={className} data-play={play || undefined}>
      {children}
    </div>
  )
}
