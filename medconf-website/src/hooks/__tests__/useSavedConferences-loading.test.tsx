// F5 M-1: the saved-events hook reports `loading` until the saved ids are known, so /saved, /calendar and the
// dashboard never flash their empty state (server HTML and first client render both read as loading).
import { describe, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'

const saved = vi.hoisted(() => ({ loaded: false, ids: new Set<number>() }))
vi.mock('@/lib/supabase', () => ({ createSupabaseClient: () => ({}) }))
vi.mock('@/hooks/useAuth', () => ({ useAuth: () => ({ user: null }) }))
vi.mock('@/hooks/useSaved', () => ({
  useSaved: () => ({ savedIds: saved.ids, isSaved: () => false, toggleSave: () => {}, loaded: saved.loaded }),
}))

import { useSavedConferences } from '../useSavedConferences'

function Probe() {
  const { loading } = useSavedConferences()
  return <p>{loading ? 'loading' : 'ready'}</p>
}

describe('useSavedConferences loading', () => {
  it('is loading before the saved ids are loaded (server HTML shows the skeleton, not the empty state)', () => {
    saved.loaded = false
    expect(renderToStaticMarkup(<Probe />)).toContain('loading')
  })
  it('settles once the ids are known and nothing is saved / the visitor is signed out', () => {
    saved.loaded = true
    expect(renderToStaticMarkup(<Probe />)).toContain('ready')
  })
})
