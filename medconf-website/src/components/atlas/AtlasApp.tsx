'use client'

// The Atlas page shell: fetches /api/atlas once, decodes it, and shows the full-screen map under the Atlas top bar,
// with a loading cover, an error screen with retry, a no-WebGL fallback and graphics-context recovery.
//
// ATLAS-B2 plugs in here: the filter state becomes the `include` / `includeSession` options of placeEvents()
// (one filtered list feeds every number), `onSelect` opens the popup / panel / sheet, and the AtlasMapHandle drives
// the right-hand controls, Near me and the URL state.

import * as React from 'react'
import Link from 'next/link'
import { useTheme } from 'next-themes'
import { RotateCw } from 'lucide-react'
import { Logo } from '@/components/brand/Logo'
import { Button } from '@/components/ui/button'
import { AtlasTopBar } from '@/components/atlas/AtlasTopBar'
import { AtlasMap, type AtlasFatal, type AtlasMapHandle, type AtlasSelection } from '@/components/atlas/AtlasMap'
import { AtlasPayloadError, decodeAtlas, type AtlasData, type AtlasPayload } from '@/lib/atlas/data'
import { placeEvents } from '@/lib/atlas/group'
import { atlasDefaultInclude } from '@/lib/atlas/filters'
import { loginHrefFor } from '@/lib/auth/gate'

type Load = { state: 'loading' } | { state: 'error'; message: string } | { state: 'ready'; data: AtlasData }

/** While the Atlas is open the page behind it must not scroll, and the hidden site header/footer must not take focus. */
function useFullScreenPage(rootRef: React.RefObject<HTMLDivElement | null>) {
  React.useEffect(() => {
    const html = document.documentElement
    const prevOverflow = html.style.overflow
    html.style.overflow = 'hidden'
    const covered = [...document.querySelectorAll<HTMLElement>('nav[aria-label="Primary"], body footer')].filter(
      (el) => !rootRef.current?.contains(el) && !el.hasAttribute('inert')
    )
    covered.forEach((el) => el.setAttribute('inert', ''))
    return () => {
      html.style.overflow = prevOverflow
      covered.forEach((el) => el.removeAttribute('inert'))
    }
  }, [rootRef])
}

export function AtlasApp() {
  const rootRef = React.useRef<HTMLDivElement>(null)
  useFullScreenPage(rootRef)

  const { resolvedTheme } = useTheme()
  const theme = resolvedTheme === 'dark' ? 'dark' : 'light'

  const [attempt, setAttempt] = React.useState(0)
  const [load, setLoad] = React.useState<Load>({ state: 'loading' })
  const [fatal, setFatal] = React.useState<AtlasFatal | null>(null)
  const [mapReady, setMapReady] = React.useState(false)
  const [contextLost, setContextLost] = React.useState(false)
  const handleRef = React.useRef<AtlasMapHandle | null>(null)

  React.useEffect(() => {
    const ctrl = new AbortController()
    fetch('/api/atlas', { credentials: 'same-origin', signal: ctrl.signal })
      .then(async (res) => {
        if (res.status === 401) {
          window.location.assign(loginHrefFor('/atlas'))
          return
        }
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        const data = decodeAtlas((await res.json()) as AtlasPayload)
        setLoad({ state: 'ready', data })
      })
      .catch((err: unknown) => {
        if (ctrl.signal.aborted) return
        console.warn('[atlas] data failed', err)
        setLoad({
          state: 'error',
          message: err instanceof AtlasPayloadError ? 'The map data was not in the expected shape.' : 'The events could not be loaded.',
        })
      })
    return () => ctrl.abort()
  }, [attempt])

  const retry = React.useCallback(() => {
    setLoad({ state: 'loading' })
    setFatal(null)
    setMapReady(false)
    setContextLost(false)
    setAttempt((a) => a + 1)
  }, [])

  const data = load.state === 'ready' ? load.data : null
  // B1: the directory's default view (non-clinical events hidden). B2 replaces this with the filter state.
  const placements = React.useMemo(() => (data ? placeEvents(data, { include: atlasDefaultInclude }) : null), [data])

  const onReady = React.useCallback((handle: AtlasMapHandle) => {
    handleRef.current = handle
    setMapReady(true)
  }, [])
  const onSelect = React.useCallback((sel: AtlasSelection | null) => {
    // B2 opens the popup / panel / sheet here; B1 only pauses the spin on the chosen city.
    handleRef.current?.setSelected(sel?.key ?? null)
  }, [])

  // A lost graphics context that does not come back within 8 s offers a full reload of the map.
  const [contextStuck, setContextStuck] = React.useState(false)
  React.useEffect(() => {
    if (!contextLost) return
    const t = window.setTimeout(() => setContextStuck(true), 8000)
    return () => {
      window.clearTimeout(t)
      setContextStuck(false)
    }
  }, [contextLost])

  const failed = load.state === 'error' || fatal === 'load'
  const unsupported = fatal === 'unsupported'
  const coverDone = mapReady || failed || unsupported

  return (
    <div ref={rootRef} data-lenis-prevent className="atlas-root fixed inset-0 z-[45] overflow-hidden bg-bg text-fg">
      {data && placements && !failed && !unsupported && (
        <AtlasMap
          key={attempt}
          data={data}
          placements={placements}
          theme={theme}
          onReady={onReady}
          onFatal={setFatal}
          onSelect={onSelect}
          onContextLost={setContextLost}
        />
      )}

      <AtlasTopBar />

      {placements && mapReady && (
        <p className="sr-only" aria-live="polite">
          {`${placements.placedEvents.toLocaleString('en-GB')} events on the map in ${placements.cities.size.toLocaleString('en-GB')} cities. ${placements.online.toLocaleString('en-GB')} online events are in the directory list.`}
        </p>
      )}

      {/* Loading cover: the MC mark on the page colour, gone once the first frame with pins is drawn. */}
      <div
        className="atlas-cover absolute inset-0 z-10 grid place-items-center bg-bg"
        data-state={coverDone ? 'done' : 'loading'}
        aria-hidden={coverDone}
      >
        <div className="flex flex-col items-center gap-3" role="status">
          <Logo size="md" wordmark={false} />
          <p className="font-mono text-[11px] tracking-[0.06em] text-fg-muted uppercase">Loading the Atlas</p>
        </div>
      </div>

      {(failed || unsupported) && (
        <div className="absolute inset-0 z-10 grid place-items-center bg-bg px-6 pt-24">
          <div className="max-w-sm text-center" role="alert">
            <Logo size="md" wordmark={false} className="mx-auto" />
            {unsupported ? (
              <>
                <h1 className="mt-4 text-lg font-semibold">This browser cannot show the map</h1>
                <p className="mt-2 text-sm text-fg-muted">
                  The Atlas needs WebGL graphics, which are switched off or not available here. Every event is in the directory list.
                </p>
              </>
            ) : (
              <>
                <h1 className="mt-4 text-lg font-semibold">The Atlas could not load</h1>
                <p className="mt-2 text-sm text-fg-muted">
                  {load.state === 'error' ? load.message : 'The map could not be drawn.'} Check your connection and try again, or use the directory list.
                </p>
              </>
            )}
            <div className="mt-5 flex flex-wrap justify-center gap-2">
              {!unsupported && (
                <Button onClick={retry} className="pointer-coarse:h-11">
                  <RotateCw aria-hidden />
                  Try again
                </Button>
              )}
              <Button asChild variant={unsupported ? 'default' : 'outline'} className="pointer-coarse:h-11">
                <Link href="/conferences">Open the directory list</Link>
              </Button>
            </div>
          </div>
        </div>
      )}

      {contextLost && (
        <div className="absolute inset-x-0 bottom-16 z-20 flex justify-center px-4" role="status">
          <div className="flex items-center gap-3 rounded-xl border border-border bg-surface px-4 py-3 text-sm shadow-md">
            <span>{contextStuck ? 'The map stopped drawing.' : 'Restoring the map…'}</span>
            {contextStuck && (
              <Button size="sm" onClick={retry} className="pointer-coarse:h-11">
                Reload the map
              </Button>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
