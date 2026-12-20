'use client'

import * as React from 'react'
import { useReveal, type RevealOptions } from './useReveal'

type RevealTag = 'div' | 'section' | 'article' | 'header' | 'footer' | 'ul' | 'ol' | 'li' | 'p' | 'h1' | 'h2' | 'h3' | 'span'

/**
 * Scroll-reveal wrapper: opacity + 8px rise, 300 ms, once. See `useReveal` for the safety
 * contract (visible without JS and at first paint; hidden only after hydration and only
 * below the fold).
 *
 *   <Reveal as="section">…</Reveal>
 *   <Reveal blur as="h2">Public heading</Reveal>      // <=4px blur, public headings only
 *   <Reveal stagger as="ul">{rows}</Reveal>            // children 40 ms apart, max 6 steps
 *
 * Do not wrap anything in the first viewport, keyboard-driven UI or frequently re-rendered lists.
 */
export function Reveal({
  as = 'div',
  blur,
  stagger,
  className,
  children,
  ...rest
}: RevealOptions & {
  as?: RevealTag
  className?: string
  children?: React.ReactNode
} & Omit<React.HTMLAttributes<HTMLElement>, 'className' | 'children'>) {
  const ref = useReveal<HTMLElement>({ blur, stagger })
  return React.createElement(as, { ref, className, ...rest }, children)
}
