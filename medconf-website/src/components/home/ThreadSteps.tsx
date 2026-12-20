'use client'

// src/components/home/ThreadSteps.tsx
//
// "The thread" (KINETIC_PLAN §3, from dakshgajjar.com): one brand-teal line that is drawn as the visitor scrolls
// through the section and links four steps. It explains the product in order (find, save, get reminded, log CPD),
// which is a valid purpose for scroll motion.
//
// How it works (Level 2 decisions, recorded):
//  - The line is built from the MEASURED centres of the step dots (thread-geometry), so it always passes through
//    them on a 4-column desktop layout and on the one-column phone layout (vertical line, dots on its left).
//    It is rebuilt when the section resizes (ResizeObserver).
//  - Scroll progress comes from motion's useScroll (one passive observer inside the library, no scroll listener of
//    our own). Each change writes stroke-dashoffset and a data-on flag straight onto the DOM nodes: no React state
//    changes while scrolling, so nothing re-renders and nothing is laid out.
//  - A dot fills when the drawn line reaches it (fractions measured from the geometry).
//  - Reduced motion: the line is fully drawn, every step lit, and no scroll subscription is made.
//  - No JavaScript: the four steps are plain content (list, headings, text). Only the line and the lit dots are
//    JS-only decoration; nothing is hidden while waiting for them.

import * as React from 'react'
import { useMotionValueEvent, useReducedMotion, useScroll } from 'motion/react'
import { buildThreadPath, drawnShare, pointFractions, stepsLit, type Point } from './thread-geometry'
import s from './thread.module.css'

export interface ThreadStep {
  /** Mono caption, e.g. "01 / Find". */
  label: string
  title: string
  body: string
  /** A short example of the result, e.g. "Saved. Reminders set." */
  example: string
}

interface Geometry {
  width: number
  height: number
  d: string
  fractions: number[]
}

export function ThreadSteps({ steps }: { steps: ThreadStep[] }) {
  const reduced = useReducedMotion()
  const rootRef = React.useRef<HTMLOListElement | null>(null)
  const pathRef = React.useRef<SVGPathElement | null>(null)
  const stepEls = React.useRef<Array<HTMLLIElement | null>>([])
  const dotEls = React.useRef<Array<HTMLSpanElement | null>>([])
  const lengthRef = React.useRef(0)
  const fractionsRef = React.useRef<number[]>([])
  const [geo, setGeo] = React.useState<Geometry | null>(null)

  const { scrollYProgress } = useScroll({ target: rootRef, offset: ['start 0.85', 'end 0.6'] })

  /** Write the line and the dots for a given section progress (0..1). DOM only. */
  const apply = React.useCallback(
    (progress: number) => {
      const path = pathRef.current
      if (path && lengthRef.current) path.style.strokeDashoffset = String(lengthRef.current * (1 - drawnShare(progress)))
      const fractions = fractionsRef.current
      if (!fractions.length) return
      stepsLit(fractions, progress).forEach((lit, i) => {
        const el = stepEls.current[i]
        const value = lit ? 'true' : 'false'
        if (el && el.dataset.on !== value) el.dataset.on = value
      })
    },
    []
  )

  // Measure the dots and (re)build the line. Runs on mount and whenever the section changes size.
  React.useEffect(() => {
    const root = rootRef.current
    if (!root) return
    let raf = 0
    const measure = () => {
      const box = root.getBoundingClientRect()
      const points: Point[] = []
      for (const dot of dotEls.current) {
        if (!dot) return
        const r = dot.getBoundingClientRect()
        points.push({ x: r.left - box.left + r.width / 2, y: r.top - box.top + r.height / 2 })
      }
      fractionsRef.current = pointFractions(points)
      setGeo({ width: box.width, height: box.height, d: buildThreadPath(points), fractions: fractionsRef.current })
    }
    // ResizeObserver delivers an initial observation on observe(), so this also measures once on mount.
    const ro = new ResizeObserver(() => {
      cancelAnimationFrame(raf)
      raf = requestAnimationFrame(measure)
    })
    ro.observe(root)
    return () => {
      cancelAnimationFrame(raf)
      ro.disconnect()
    }
  }, [])

  // A new line: set up its dash and paint the current progress (fully drawn under reduced motion).
  React.useEffect(() => {
    const path = pathRef.current
    if (!geo || !path) return
    const length = path.getTotalLength()
    lengthRef.current = length
    path.style.strokeDasharray = String(length)
    apply(reduced ? 1 : scrollYProgress.get())
  }, [geo, reduced, apply, scrollYProgress])

  useMotionValueEvent(scrollYProgress, 'change', (value) => {
    if (!reduced) apply(value)
  })

  return (
    <ol ref={rootRef} className={s.root} aria-label="How it works, in four steps">
      {steps.map((step, i) => (
        <li
          key={step.label}
          ref={(el) => {
            stepEls.current[i] = el
          }}
          className={s.step}
          data-on="false"
        >
          <span
            ref={(el) => {
              dotEls.current[i] = el
            }}
            className={s.dot}
            aria-hidden
          />
          <span className={`type-mono-label ${s.label}`}>{step.label}</span>
          <h3 className={`type-h3 ${s.title}`}>{step.title}</h3>
          <p className={s.body}>{step.body}</p>
          <span className={s.chip}>{step.example}</span>
        </li>
      ))}
      {geo && (
        <svg className={s.svg} width={geo.width} height={geo.height} viewBox={`0 0 ${geo.width} ${geo.height}`} aria-hidden focusable="false">
          <path className={s.base} d={geo.d} />
          {/* Hidden until the effect has measured the length (no flash of a fully drawn line). */}
          <path ref={pathRef} className={s.draw} d={geo.d} style={{ strokeDasharray: 100000, strokeDashoffset: 100000 }} />
        </svg>
      )}
    </ol>
  )
}
