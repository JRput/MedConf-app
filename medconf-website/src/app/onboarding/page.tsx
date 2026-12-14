// src/app/onboarding/page.tsx
//
// Three steps — name (required), specialty, then grade (+ an optional home region, UX Brief E §1). Still writes to
// `user_profiles` with the same columns the old wizard used (see
// supabase_schema.sql:177-199); the fields this version does not collect
// (institution, country, region) are simply left out of the
// upsert payload so they keep their existing value (or the DB default).
//
// `specialty` now stores the canonical taxonomy parent SLUG (see
// ../../lib/taxonomy/specialties.ts) rather than a raw label string, so the
// dashboard's queryDirectory-based "Deadlines in {specialty}" /
// "New in {specialty}" tiles can filter on it directly. NOTE for whoever
// owns medconf-scraper/fire_specialty_alerts.py: that cron still does an
// exact `.ilike("specialty", profile.specialty)` against the raw
// `conferences.specialty` column — it will need to expand the slug via
// `rawValuesForParent` (same approach as directory-query.ts) to keep
// matching multi-word parents correctly; single-word parents whose slug
// happens to equal the raw label (e.g. "cardiology") still match today by
// ilike's case-insensitive equality, but that's incidental, not intended.
'use client'

import { Suspense, useEffect, useState } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import { ArrowLeft, ArrowRight, CheckCircle, Loader2 } from 'lucide-react'
import { createSupabaseClient } from '@/lib/supabase'
import { useAuth } from '@/hooks/useAuth'
import { SpecialtyCombobox } from '@/components/account/SpecialtyCombobox'
import { GradeSelect } from '@/components/account/GradeSelect'
import { Button } from '@/components/ui/button'
import { safeNextPath } from '@/lib/auth/password'
import { emailStatus, saveEmailPref } from '@/lib/email/status'
import { isUnder } from '@/lib/auth/gate'
import { clearNextCookie, readNextCookie } from '@/lib/auth/next-cookie'
import { AuthField } from '@/components/auth/AuthCard'
import { validateFullName, FULL_NAME_MAX } from '@/lib/profile/validate-name'
import { HomeRegionField } from '@/components/account/HomeRegionField'
import { NO_HOME, saveHomePlace, type HomePlace } from '@/lib/profile/home-region'
import { providerFullName } from '@/lib/auth/oauth'

export default function OnboardingPage() {
  // useSearchParams needs a Suspense boundary for static prerender.
  return (
    <Suspense fallback={null}>
      <OnboardingWizard />
    </Suspense>
  )
}

function OnboardingWizard() {
  const { user, loading: authLoading } = useAuth()
  const router = useRouter()
  const searchParams = useSearchParams()
  // ?next= wins (validated); the same-device mc_next cookie is the fallback.
  const notOnboarding = (n: string) => (n && !isUnder(n.split(/[?#]/)[0], ['/onboarding']) ? n : '')
  const queryNext = notOnboarding(safeNextPath(searchParams.get('next'), ''))
  const destination = () => queryNext || notOnboarding(readNextCookie()) || '/dashboard'
  const supabase = createSupabaseClient()

  const [step, setStep] = useState<1 | 2 | 3>(1)
  const [fullName, setFullName] = useState('')
  const [nameError, setNameError] = useState('')
  const [specialtySlug, setSpecialtySlug] = useState<string | null>(null)
  const [grade, setGrade] = useState<string | null>(null)
  // Optional (UX Brief E §1): never required, saved only when chosen.
  const [home, setHome] = useState<HomePlace>(NO_HOME)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [wantsDigest, setWantsDigest] = useState(false)
  const emailsLive = emailStatus() === 'live'
  const [loadingProfile, setLoadingProfile] = useState(true)

  useEffect(() => {
    if (authLoading) return
    if (!user) {
      router.push('/auth/login')
      return
    }

    supabase
      .from('user_profiles')
      .select('full_name, specialty, role, profile_completed_at')
      .eq('id', user.id)
      .maybeSingle()
      .then(({ data }) => {
        if (data?.profile_completed_at) {
          const dest = destination()
          clearNextCookie()
          router.push(dest)
          return
        }
        // Name step prefill: the saved name, else (Google / LinkedIn sign-up, UX Brief E §4) the provider's name. Only
        // the name is read from the provider's metadata; nothing else it sends is used or stored.
        const prefill = data?.full_name || providerFullName(user.user_metadata)
        if (prefill) setFullName(prefill)
        if (data?.specialty) setSpecialtySlug(data.specialty)
        if (data?.role) setGrade(data.role)
        setLoadingProfile(false)
      })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user, authLoading, router])

  const handleNameNext = () => {
    const problem = validateFullName(fullName)
    if (problem) {
      setNameError(problem)
      return
    }
    setNameError('')
    setError('')
    setStep(2)
  }

  const handleNext = () => {
    if (!specialtySlug) {
      setError('Please select your specialty')
      return
    }
    setError('')
    setStep(3)
  }

  const handleDone = async () => {
    if (!grade) {
      setError('Please select your grade')
      return
    }
    if (!user) return
    // Defence in depth: the name step can't be skipped, but never save without it.
    const nameProblem = validateFullName(fullName)
    if (nameProblem) {
      setNameError(nameProblem)
      setStep(1)
      return
    }

    setSaving(true)
    setError('')
    try {
      const nowIso = new Date().toISOString()
      const { error: profileError } = await supabase.from('user_profiles').upsert(
        {
          id: user.id,
          email: user.email ?? '',
          full_name: fullName.trim(),
          role: grade,
          specialty: specialtySlug,
          profile_completed_at: nowIso,
          // Watermark for the specialty-alert cron — see the old wizard's
          // comment, carried over unchanged: stamping NOW() means a new user
          // is only alerted about events added after they joined.
          last_specialty_alert_at: nowIso,
        },
        { onConflict: 'id' }
      )

      if (profileError) {
        console.error('Profile save failed:', profileError)
        setError('Could not save your profile. Please try again.')
        return
      }

      // Best effort: a failure here must not block completion.
      const { error: prefsError } = await supabase.from('notification_preferences').upsert(
        {
          id: user.id,
          email_new_conferences: true,
          email_abstract_deadlines: true,
          email_price_changes: false,
          email_frequency: 'weekly',
        },
        { onConflict: 'id', ignoreDuplicates: true }
      )
      if (prefsError) console.warn('[onboarding] preferences upsert failed', prefsError.name ?? prefsError.code)
      // Optional home region, best effort in its own write: it can be set again in Settings and must never block.
      if (home.kind !== 'none') {
        const homeResult = await saveHomePlace(supabase, user.id, home)
        if (homeResult.error !== null) console.warn('[onboarding] home region not saved')
      }
      // Optional, unticked by default, only offered once emails are live. Best effort.
      if (emailsLive && wantsDigest) await saveEmailPref(supabase, user.id, 'email_digest', true)

      // Hard navigation: the client router cache may hold a /dashboard prefetch
      // from before the profile was complete, which replays the bounce back here.
      const dest = destination()
      clearNextCookie()
      router.refresh()
      window.location.assign(dest)
    } catch (err) {
      console.error('Onboarding failed:', err)
      setError('Could not save your profile. Please try again.')
    } finally {
      setSaving(false)
    }
  }

  if (authLoading || loadingProfile) {
    return (
      <div className="flex min-h-[calc(100vh-4rem)] items-center justify-center">
        <Loader2 className="size-6 animate-spin text-fg-subtle" />
      </div>
    )
  }

  return (
    <div className="flex min-h-[calc(100vh-4rem)] items-center justify-center px-4 py-12">
      <div className="w-full max-w-md">
        <div className="mb-8 flex items-center justify-center gap-3">
          {[1, 2, 3].map((n, i) => (
            <div key={n} className="flex items-center gap-3">
              <div className={`size-2.5 rounded-full transition-colors ${step >= n ? 'bg-brand' : 'bg-border'}`} />
              {i < 2 && <div className={`h-0.5 w-12 transition-colors ${step > n ? 'bg-brand' : 'bg-border'}`} />}
            </div>
          ))}
        </div>

        <div className="mb-8 text-center">
          <h1 className="type-h1 text-fg-strong">
            {step === 1 ? 'What’s your name?' : step === 2 ? 'What’s your specialty?' : 'What’s your grade?'}
          </h1>
          <p className="mt-1.5 type-body text-fg-muted">
            {step === 1
              ? 'Step 1 of 3 — so we can greet you properly.'
              : step === 2
                ? 'Step 2 of 3 — we use this to surface relevant events on your dashboard.'
                : 'Step 3 of 3 — almost done.'}
          </p>
        </div>

        <div className="space-y-5 rounded-lg border border-border bg-surface p-6">
          {step === 1 ? (
            <form
              id="name-form"
              noValidate
              onSubmit={(e) => {
                e.preventDefault()
                handleNameNext()
              }}
            >
              <AuthField
                id="full_name"
                name="full_name"
                label="Your name"
                type="text"
                autoComplete="name"
                autoFocus
                maxLength={FULL_NAME_MAX}
                placeholder="Your full name"
                value={fullName}
                onChange={(e) => {
                  setFullName(e.target.value)
                  if (nameError) setNameError('')
                }}
                error={nameError || undefined}
              />
            </form>
          ) : step === 2 ? (
            <SpecialtyCombobox value={specialtySlug} onChange={setSpecialtySlug} />
          ) : (
            <div className="space-y-4">
              <GradeSelect value={grade} onChange={setGrade} />
              <div className="space-y-1.5">
                <p id="onboarding-home-label" className="type-small font-medium text-fg">
                  Where are you based? <span className="font-normal text-fg-muted">(optional)</span>
                </p>
                <div role="group" aria-labelledby="onboarding-home-label">
                  <HomeRegionField value={home} onChange={setHome} disabled={saving} idPrefix="onboarding-home" />
                </div>
                <p className="text-[0.8125rem] text-fg-muted">We list events near you first. You can change this in Settings.</p>
              </div>
              {emailsLive && (
                <label className="flex cursor-pointer items-start gap-2.5 type-small text-fg">
                  <input
                    type="checkbox"
                    checked={wantsDigest}
                    onChange={(e) => setWantsDigest(e.target.checked)}
                    className="mt-0.5 size-4 shrink-0 accent-brand"
                  />
                  <span>
                    Send me a weekly digest
                    <span className="block text-fg-muted">Events matching your specialty, on Mondays. Unsubscribe any time.</span>
                  </span>
                </label>
              )}
            </div>
          )}

          {error && <p role="alert" className="text-[0.8125rem] text-danger-text">{error}</p>}

          <div className="flex gap-3">
            {step > 1 && (
              <Button type="button" size="lg" variant="outline" onClick={() => setStep(step === 3 ? 2 : 1)} disabled={saving}>
                <ArrowLeft className="size-4" />
                Back
              </Button>
            )}
            {step === 1 ? (
              <Button type="submit" size="lg" form="name-form" className="flex-1">
                Continue
                <ArrowRight className="size-4" />
              </Button>
            ) : step === 2 ? (
              <Button type="button" size="lg" className="flex-1" onClick={handleNext}>
                Continue
                <ArrowRight className="size-4" />
              </Button>
            ) : (
              <Button type="button" size="lg" className="flex-1" onClick={handleDone} disabled={saving}>
                {saving ? <Loader2 className="size-4 animate-spin" /> : <CheckCircle className="size-4" />}
                {saving ? 'Saving…' : 'Done'}
              </Button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
