'use client'

// Renders a long list a page at a time (London has 267 events): the next page mounts when a sentinel comes within
// 400 px of the scroll box's bottom. Keyboard users reach every item: Tab into the last rendered card scrolls the
// box, which brings the sentinel in and mounts the next page.

import * as React from 'react'

export function ProgressiveList<T>({
  items,
  render,
  rootRef,
  pageSize = 30,
  resetKey,
  empty,
  minCount = 0,
}: {
  items: readonly T[]
  render: (item: T, index: number) => React.ReactNode
  rootRef: React.RefObject<HTMLElement | null>
  pageSize?: number
  /** a new value starts again from the first page */
  resetKey?: unknown
  empty?: React.ReactNode
  /** render at least this many (an item opened from search must be mounted to scroll to it) */
  minCount?: number
}) {
  const [shown, setShown] = React.useState({ key: resetKey, n: pageSize })
  // A new list starts from the first page (derived during render, not in an effect).
  const n = Math.max(shown.key === resetKey ? shown.n : pageSize, minCount)
  if (shown.key !== resetKey) setShown({ key: resetKey, n: pageSize })
  const sentinel = React.useRef<HTMLDivElement>(null)

  React.useEffect(() => {
    const el = sentinel.current
    if (!el || n >= items.length) return
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((x) => x.isIntersecting)) setShown((s) => ({ key: s.key, n: s.n + pageSize }))
      },
      { root: rootRef.current, rootMargin: '400px' }
    )
    io.observe(el)
    return () => io.disconnect()
  }, [n, items.length, pageSize, rootRef])

  if (!items.length) return <>{empty}</>
  return (
    <>
      {items.slice(0, n).map((item, i) => render(item, i))}
      {n < items.length && <div ref={sentinel} aria-hidden className="h-px" />}
    </>
  )
}

/** Make sure an item deep in a progressive list is mounted (search / shared link opens a city on that event). */
export function pageSizeToShow(index: number, pageSize = 30): number {
  return Math.max(pageSize, Math.ceil((index + 1) / pageSize) * pageSize)
}
