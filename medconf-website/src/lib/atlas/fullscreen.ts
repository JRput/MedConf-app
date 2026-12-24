'use client'

// Atlas full screen (ATLAS-P3-T1). Pure helpers over a Document-shaped object plus one hook shared by AtlasApp and
// AtlasTeaser. The page element asked for is `document.documentElement` (not the Atlas root) so things portaled to
// <body> (toast, Radix menus, the More filters drawer) stay visible. State is always read back from the browser's own
// fullscreen state (never a local guess), so Esc / F11 outside the page updates the button. Nothing is stored and
// nothing goes in the URL: browsers only allow fullscreen from a click.
//
// Escape: where `navigator.keyboard.lock` exists (Chromium) we lock Escape after entering, so it reaches the page and
// closes layers one at a time (lib/atlas/layers.ts; 'fullscreen' is the bottom-most layer). Without keyboard lock
// (Firefox, Safari) the browser's own first Escape leaves fullscreen; that is accepted.

import * as React from 'react'

export interface FsElement {
  requestFullscreen?: () => Promise<void>
  webkitRequestFullscreen?: () => Promise<void> | void
}
export interface FsKeyboard {
  lock?: (keys?: string[]) => Promise<void>
  unlock?: () => void
}
export interface FsDocument {
  documentElement: FsElement
  fullscreenEnabled?: boolean
  webkitFullscreenEnabled?: boolean
  fullscreenElement?: Element | null
  webkitFullscreenElement?: Element | null
  exitFullscreen?: () => Promise<void>
  webkitExitFullscreen?: () => Promise<void> | void
}

export function fullscreenSupported(doc: FsDocument | undefined): boolean {
  if (!doc) return false
  return !!(doc.fullscreenEnabled || doc.webkitFullscreenEnabled)
}

export function isFullscreen(doc: FsDocument | undefined): boolean {
  if (!doc) return false
  return !!(doc.fullscreenElement || doc.webkitFullscreenElement)
}

/** Ask for fullscreen on the page element. Resolves true when the request was accepted; never throws. */
export async function enterFullscreen(doc: FsDocument): Promise<boolean> {
  try {
    const el = doc.documentElement
    if (el.requestFullscreen) await el.requestFullscreen()
    else if (el.webkitRequestFullscreen) await el.webkitRequestFullscreen()
    else return false
    return true
  } catch {
    return false
  }
}

/** Leave fullscreen. Never throws. */
export async function leaveFullscreen(doc: FsDocument): Promise<void> {
  try {
    if (doc.exitFullscreen) await doc.exitFullscreen()
    else if (doc.webkitExitFullscreen) await doc.webkitExitFullscreen()
  } catch {
    /* already out, or refused: the change event is the truth */
  }
}

export async function lockEscape(kb: FsKeyboard | undefined): Promise<void> {
  try {
    if (kb && typeof kb.lock === 'function') await kb.lock(['Escape'])
  } catch {
    /* not allowed here: the browser's own Escape leaves fullscreen */
  }
}

export function unlockEscape(kb: FsKeyboard | undefined): void {
  try {
    if (kb && typeof kb.unlock === 'function') kb.unlock()
  } catch {
    /* nothing to release */
  }
}

function pageDoc(): (FsDocument & FsEvents) | undefined {
  return typeof document === 'undefined' ? undefined : (document as unknown as FsDocument & FsEvents)
}
function pageKeyboard(): FsKeyboard | undefined {
  return typeof navigator === 'undefined' ? undefined : (navigator as unknown as { keyboard?: FsKeyboard }).keyboard
}

export interface FsEvents {
  addEventListener: (type: string, fn: () => void) => void
  removeEventListener: (type: string, fn: () => void) => void
}

/**
 * Follow the browser's real fullscreen state. Calls `onState` now and on every (webkit)fullscreenchange; releases the
 * Escape lock when fullscreen ends; the returned cleanup leaves fullscreen if the page is still in it (unmount).
 */
export function watchFullscreen(
  doc: FsDocument & FsEvents,
  kb: FsKeyboard | undefined,
  onState: (supported: boolean, active: boolean) => void
): () => void {
  const supported = fullscreenSupported(doc)
  onState(supported, isFullscreen(doc))
  const onChange = () => {
    const now = isFullscreen(doc)
    onState(supported, now)
    if (!now) unlockEscape(kb)
  }
  doc.addEventListener('fullscreenchange', onChange)
  doc.addEventListener('webkitfullscreenchange', onChange)
  return () => {
    doc.removeEventListener('fullscreenchange', onChange)
    doc.removeEventListener('webkitfullscreenchange', onChange)
    // Leaving the Atlas never leaves the next page stuck full screen.
    if (isFullscreen(doc)) {
      unlockEscape(kb)
      void leaveFullscreen(doc)
    }
  }
}

/**
 * Click handler body: enter (then lock Escape where possible) or leave. Resolves when done; never throws.
 * `isDisposed` (F-ATLAS-P3 M1): the Atlas may unmount while the browser is still switching (a link clicked during the
 * transition). The unmount cleanup then sees "not full screen" and does nothing, so when the request lands after it,
 * this leaves full screen again and never locks Escape: the next page is never stuck full screen.
 */
export async function toggleFullscreen(
  doc: FsDocument,
  kb: FsKeyboard | undefined,
  isDisposed: () => boolean = () => false
): Promise<void> {
  if (isFullscreen(doc)) {
    unlockEscape(kb)
    await leaveFullscreen(doc)
    return
  }
  if (!(await enterFullscreen(doc))) return
  if (isDisposed()) {
    unlockEscape(kb)
    await leaveFullscreen(doc)
    return
  }
  await lockEscape(kb)
  if (isDisposed()) {
    unlockEscape(kb)
    await leaveFullscreen(doc)
  }
}

export interface AtlasFullscreen {
  /** false on the server, on the first client render, and where the browser has no fullscreen (iPhone Safari) */
  supported: boolean
  active: boolean
  toggle: () => void
  exit: () => void
}

export function useAtlasFullscreen(): AtlasFullscreen {
  const [supported, setSupported] = React.useState(false)
  const [active, setActive] = React.useState(false)
  const disposed = React.useRef(false)

  React.useEffect(() => {
    const doc = pageDoc()
    if (!doc) return
    disposed.current = false
    const stop = watchFullscreen(doc, pageKeyboard(), (sup, act) => {
      setSupported(sup)
      setActive(act)
    })
    return () => {
      disposed.current = true
      stop()
    }
  }, [])

  const exit = React.useCallback(() => {
    const doc = pageDoc()
    if (!doc) return
    unlockEscape(pageKeyboard())
    void leaveFullscreen(doc)
  }, [])

  const toggle = React.useCallback(() => {
    const doc = pageDoc()
    if (!doc) return
    if (isFullscreen(doc)) {
      exit()
      return
    }
    void toggleFullscreen(doc, pageKeyboard(), () => disposed.current)
  }, [exit])

  return { supported, active, toggle, exit }
}
