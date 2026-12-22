'use client'

// src/app/global-error.tsx
//
// Last-resort boundary: it replaces the root layout, so it brings its own <html> and <body>, loads the stylesheet and
// uses system fonts (the next/font variables do not exist here). next-themes is not mounted, so the `dark` class comes
// from prefers-color-scheme twice: a tiny script before first paint (server render) and a layout effect, because React 19
// does not run an inline script when this boundary mounts on the client after a crash. Plain anchors (a full reload is
// what a broken root needs).
// error.message and the stack never reach the visitor; the error goes to the console only.

import { useEffect, useLayoutEffect } from 'react'
import './globals.css'

const THEME_SCRIPT = `try{if(window.matchMedia('(prefers-color-scheme: dark)').matches)document.documentElement.classList.add('dark')}catch(e){}`

const BTN =
  'press inline-flex h-11 items-center justify-center rounded-md px-5 text-[0.9375rem] font-medium outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-bg'

export default function GlobalError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    console.error(error)
  }, [error])

  // Client-side mount (the usual case: the root crashed after hydration): set the theme before paint and follow a
  // system change while the page is open.
  useLayoutEffect(() => {
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    const apply = () => document.documentElement.classList.toggle('dark', mq.matches)
    apply()
    mq.addEventListener('change', apply)
    return () => mq.removeEventListener('change', apply)
  }, [])

  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
        <title>Something went wrong</title>
      </head>
      <body className="min-h-screen bg-bg text-fg antialiased">
        <main className="mx-auto w-full max-w-[1320px] px-4 py-16 sm:px-6 sm:py-24">
          <p className="type-mono-label text-fg-subtle">Error</p>
          <h1 className="type-poster mt-4 max-w-[14ch] text-fg-strong">Something went wrong</h1>
          <p className="type-body mt-5 max-w-[52ch] text-fg-muted">
            The page could not be loaded. Try again, and if it keeps happening, come back in a few minutes.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <button type="button" onClick={reset} className={`${BTN} cursor-pointer bg-brand text-fg-onbrand`}>
              Try again
            </button>
            {/* A plain anchor on purpose: the root layout is gone, so a full reload is the safe way home. */}
            {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
            <a href="/" className={`${BTN} border border-border bg-surface text-fg`}>
              Home
            </a>
          </div>
        </main>
      </body>
    </html>
  )
}
