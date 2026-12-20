'use client'

// The client half of the switch described in js-collapse.ts.
import { useSyncExternalStore } from 'react'
import { JS_COLLAPSE_CLASS } from './js-collapse'

const noopSubscribe = () => () => {}

/** True only on the client, after hydration, when the page's collapse styles are really applied. False in the server HTML. */
export function useJsCollapse(): boolean {
  return useSyncExternalStore(
    noopSubscribe,
    () => document.documentElement.classList.contains(JS_COLLAPSE_CLASS),
    () => false,
  )
}
