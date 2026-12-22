// src/components/dashboard/FadeSwap.tsx
//
// Skeleton -> content cross-fade (KINETIC_PLAN §4.4): while `loading` the children (which render their own
// skeleton) show as they are; when loading ends the real content mounts inside a wrapper that fades in over 150 ms.
// Opacity only, so no layout change and nothing to hold back for reduced motion.

import s from './fade.module.css'

export function FadeSwap({ loading, children }: { loading: boolean; children: React.ReactNode }) {
  return (
    <div key={loading ? 'loading' : 'ready'} className={loading ? undefined : s.in}>
      {children}
    </div>
  )
}
