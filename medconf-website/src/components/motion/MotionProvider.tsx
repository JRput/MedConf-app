'use client'

import * as React from 'react'
import { LazyMotion } from 'motion/react'

const loadFeatures = () => import('./motion-features').then((m) => m.default)

/**
 * Mounted once in the root layout. Later tickets use the tiny `m.*` components
 * (`import * as m from 'motion/react-m'`) instead of `motion.*`, with `strict` on so a stray
 * `motion.*` import fails loudly instead of silently shipping the full bundle.
 * `motion` is MIT and sets no cookies or storage and calls no third party.
 */
export function MotionProvider({ children }: { children: React.ReactNode }) {
  return (
    <LazyMotion features={loadFeatures} strict>
      {children}
    </LazyMotion>
  )
}
