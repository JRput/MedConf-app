'use client'

// Settings → Interests and location (UX Brief E §1): optional home region and up to 3 additional specialties. Its own
// load and save, so a database without these columns yet cannot break the profile form above it.

import * as React from 'react'
import { Loader2, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { SaveButton, useSavedFlash } from './SaveButton'
import { HomeRegionField, selectClass } from '@/components/account/HomeRegionField'
import { createSupabaseClient } from '@/lib/supabase'
import {
  EXTRA_SPECIALTY_LIMIT,
  EXTRA_SPECIALTY_LIMIT_MESSAGE,
  NO_HOME,
  cleanExtraSpecialties,
  extraSpecialtyOptions,
  loadInterests,
  saveInterests,
  specialtyLabel,
  type HomePlace,
} from '@/lib/profile/home-region'

export function InterestsView({
  status,
  loadError,
  home,
  extras,
  primary,
  saving,
  saveError,
  saved,
  savedFlash = false,
  onHome,
  onExtras,
  onSave,
  onRetry,
}: {
  status: 'loading' | 'ready' | 'error'
  loadError?: string | null
  home: HomePlace
  extras: string[]
  primary: string | null
  saving: boolean
  saveError: string | null
  saved: boolean
  /** True for 2 s after a successful save: drives the button's Saved morph. */
  savedFlash?: boolean
  onHome: (h: HomePlace) => void
  onExtras: (e: string[]) => void
  onSave: () => void
  onRetry: () => void
}) {
  const atLimit = extras.length >= EXTRA_SPECIALTY_LIMIT
  const options = extraSpecialtyOptions(extras, primary)

  return (
    <div className="space-y-5 rounded-lg border border-border bg-surface p-5">
      <p className="type-small text-fg-muted">
        Optional. We use these for the <span className="font-medium text-fg">For you</span> tab in the directory and your
        new-event alerts.
      </p>

      {status === 'loading' ? (
        <p className="flex items-center gap-2 type-small text-fg-muted" role="status">
          <Loader2 className="size-4 animate-spin" aria-hidden /> Loading your interests…
        </p>
      ) : status === 'error' ? (
        <div className="flex flex-wrap items-center gap-3" role="alert">
          <p className="type-small text-danger-text">{loadError ?? 'Could not load your interests and location.'}</p>
          <Button variant="outline" size="sm" className="h-11 sm:h-8" onClick={onRetry}>
            Try again
          </Button>
        </div>
      ) : (
        <>
          <div className="space-y-1.5">
            <p className="type-mono-label text-fg-subtle" id="home-region-label">
              Home region
            </p>
            <div role="group" aria-labelledby="home-region-label">
              <HomeRegionField value={home} onChange={onHome} disabled={saving} idPrefix="settings-home" />
            </div>
            <p className="text-[0.8125rem] text-fg-muted">Events near you are listed first under For you.</p>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="extra-specialty-add" className="type-mono-label text-fg-subtle">
              Other specialties of interest
            </label>
            {extras.length > 0 && (
              <ul className="flex flex-wrap gap-2" aria-label="Chosen specialties">
                {extras.map((slug) => (
                  <li key={slug}>
                    <span className="inline-flex min-h-11 items-center gap-1 rounded-full border border-border bg-brand-subtle pl-3 pr-1 text-[0.875rem] text-fg-strong sm:min-h-8">
                      {specialtyLabel(slug)}
                      <button
                        type="button"
                        onClick={() => onExtras(extras.filter((s) => s !== slug))}
                        disabled={saving}
                        className="inline-flex size-9 items-center justify-center rounded-full text-fg-muted hover:bg-surface-hover hover:text-fg sm:size-7"
                        aria-label={`Remove ${specialtyLabel(slug)}`}
                      >
                        <X className="size-4" aria-hidden />
                      </button>
                    </span>
                  </li>
                ))}
              </ul>
            )}
            <select
              id="extra-specialty-add"
              className={selectClass}
              value=""
              disabled={saving || atLimit}
              onChange={(e) => {
                const slug = e.target.value
                if (slug) onExtras(cleanExtraSpecialties([...extras, slug], primary))
              }}
            >
              <option value="">{atLimit ? 'Limit reached' : 'Add a specialty…'}</option>
              {options.map((o) => (
                <option key={o.slug} value={o.slug}>
                  {o.label}
                </option>
              ))}
            </select>
            <p className="text-[0.8125rem] text-fg-muted" aria-live="polite">
              {atLimit ? EXTRA_SPECIALTY_LIMIT_MESSAGE : `Up to ${EXTRA_SPECIALTY_LIMIT}, as well as your main specialty above.`}
            </p>
          </div>

          <div className="flex flex-wrap items-center justify-end gap-3 pt-1">
            {saveError && (
              <p role="alert" className="mr-auto text-[0.8125rem] text-danger-text">
                {saveError}
              </p>
            )}
            {saved && !saveError && (
              <p role="status" className="mr-auto text-[0.8125rem] text-fg-muted">
                Saved.
              </p>
            )}
            <SaveButton onClick={onSave} saving={saving} saved={savedFlash} label="Save interests" />
          </div>
        </>
      )}
    </div>
  )
}

export function InterestsSection({ userId, primarySpecialty }: { userId: string; primarySpecialty: string | null }) {
  const supabase = React.useMemo(() => createSupabaseClient(), [])
  const [status, setStatus] = React.useState<'loading' | 'ready' | 'error'>('loading')
  const [loadError, setLoadError] = React.useState<string | null>(null)
  const [home, setHome] = React.useState<HomePlace>(NO_HOME)
  const [extras, setExtras] = React.useState<string[]>([])
  const [saving, setSaving] = React.useState(false)
  const [saveError, setSaveError] = React.useState<string | null>(null)
  const [saved, setSaved] = React.useState(false)
  const [attempt, setAttempt] = React.useState(0)
  const [savedFlash, flashSaved] = useSavedFlash()

  React.useEffect(() => {
    let live = true
    loadInterests(supabase, userId).then((r) => {
      if (!live) return
      if (r.error !== null) {
        setLoadError(r.error)
        setStatus('error')
        return
      }
      setHome(r.data.home)
      setExtras(r.data.extraSpecialties)
      setStatus('ready')
    })
    return () => {
      live = false
    }
  }, [supabase, userId, attempt])

  // The main specialty may have just changed above: never keep it as an "other" specialty too.
  const shown = React.useMemo(() => cleanExtraSpecialties(extras, primarySpecialty), [extras, primarySpecialty])

  const handleSave = async () => {
    setSaving(true)
    setSaveError(null)
    setSaved(false)
    const r = await saveInterests(supabase, userId, { home, extraSpecialties: shown }, primarySpecialty)
    setSaving(false)
    if (r.error !== null) {
      setSaveError(r.error)
      return
    }
    setExtras(shown)
    setSaved(true)
    flashSaved()
  }

  return (
    <InterestsView
      status={status}
      loadError={loadError}
      home={home}
      extras={shown}
      primary={primarySpecialty}
      saving={saving}
      saveError={saveError}
      saved={saved}
      savedFlash={savedFlash}
      onHome={(h) => {
        setHome(h)
        setSaved(false)
      }}
      onExtras={(e) => {
        setExtras(e)
        setSaved(false)
      }}
      onSave={handleSave}
      onRetry={() => {
        setStatus('loading')
        setAttempt((n) => n + 1)
      }}
    />
  )
}
