// src/app/settings/page.tsx
'use client'

import { useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import { Loader2, LogOut } from 'lucide-react'
import { createSupabaseClient } from '@/lib/supabase'
import { useAuth } from '@/hooks/useAuth'
import { SPECIALTY_PARENTS, canonicalSpecialty } from '@/lib/taxonomy/specialties'
import { AccountContainer, AccountSection } from '@/components/account/AccountLayout'
import { PageHeading } from '@/components/account/PageHeading'
import { SpecialtyCombobox } from '@/components/account/SpecialtyCombobox'
import { GradeSelect } from '@/components/account/GradeSelect'
import { Button } from '@/components/ui/button'
import { EventSectionNav } from '@/components/event/EventSectionNav'
import { SaveButton, useSavedFlash } from '@/components/settings/SaveButton'
import { Input } from '@/components/ui/input'
import { Separator } from '@/components/ui/separator'
import { ThemeToggle } from '@/components/theme/ThemeToggle'
import { toast } from 'sonner'
import { SpecialtyAlertToggle } from '@/components/settings/SpecialtyAlertToggle'
import { DeleteAccountSection } from '@/components/settings/DeleteAccountSection'
import { AutoReminderToggles } from '@/components/settings/AutoReminderToggles'
import { EmailToggles } from '@/components/settings/EmailToggles'
import { SavedSearchesSection } from '@/components/settings/SavedSearchesSection'
import { FollowedSocietiesSection } from '@/components/settings/FollowedSocietiesSection'
import { InterestsSection } from '@/components/settings/InterestsSection'
import { useIsAdmin } from '@/hooks/useIsAdmin'
import { EMAIL_ERROR, emailPrefsFromRow, emailStatus, saveEmailPref, type EmailColumn, type EmailPrefs } from '@/lib/email/status'
import {
  AUTO_REMIND_ERROR,
  autoRemindPrefsFromRow,
  saveAutoRemindPref,
  type AutoRemindColumn,
  type AutoRemindPrefs,
} from '@/lib/reminders/prefs'
import { FULL_NAME_MAX, validateFullName } from '@/lib/profile/validate-name'
import {
  DELETE_ACCOUNT_ERROR,
  SPECIALTY_ALERT_ERROR,
  deleteMyAccount,
  saveSpecialtyAlerts,
} from '@/components/settings/actions'

// Settings index (rail on desktop, chip row below 1024 px): same wayfinding pattern as the event page. Ids are the
// wrapper divs below; the three existing in-page anchors (#interests, #followed-societies, #saved-searches) keep working.
const SETTINGS_SECTIONS = [
  { id: 'profile', label: 'Profile' },
  { id: 'interests', label: 'Interests and location' },
  { id: 'appearance', label: 'Appearance' },
  { id: 'notifications', label: 'Notifications' },
  { id: 'followed-societies', label: 'Societies you follow' },
  { id: 'saved-searches', label: 'Saved searches' },
  { id: 'account', label: 'Account' },
  { id: 'delete-account', label: 'Delete account' },
] as const
// Chip row sits under the 64 px header; the rail has the header only.
const ANCHOR = 'scroll-mt-36 lg:scroll-mt-24'

function toSpecialtySlug(raw: string | null): string | null {
  if (!raw) return null
  if (SPECIALTY_PARENTS.some((p) => p.slug === raw)) return raw
  return canonicalSpecialty(raw).parent
}

export default function SettingsPage() {
  const { user, signOut } = useAuth()
  const router = useRouter()
  const supabase = createSupabaseClient()

  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [savedFlash, flashSaved] = useSavedFlash()
  const [fullName, setFullName] = useState('')
  const [specialtySlug, setSpecialtySlug] = useState<string | null>(null)
  // The specialty as last SAVED: the interests section filters its extras against this, not the unsaved selection.
  const [savedSpecialtySlug, setSavedSpecialtySlug] = useState<string | null>(null)
  const [grade, setGrade] = useState<string | null>(null)
  const [alertsOn, setAlertsOn] = useState(true)
  const [alertsBusy, setAlertsBusy] = useState(false)
  const [alertsStatus, setAlertsStatus] = useState<string | null>(null)
  const [alertsError, setAlertsError] = useState<string | null>(null)
  const [autoPrefs, setAutoPrefs] = useState<AutoRemindPrefs>(autoRemindPrefsFromRow(null))
  const [autoBusy, setAutoBusy] = useState(false)
  const [autoError, setAutoError] = useState<string | null>(null)
  const isAdmin = useIsAdmin()
  const [emailPrefs, setEmailPrefs] = useState<EmailPrefs>(emailPrefsFromRow(null))
  const [emailBusy, setEmailBusy] = useState(false)
  const [emailError, setEmailError] = useState<string | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)

  useEffect(() => {
    if (!user) return
    supabase
      .from('user_profiles')
      .select('full_name, specialty, role')
      .eq('id', user.id)
      .maybeSingle()
      .then(({ data }) => {
        setFullName(data?.full_name ?? '')
        setSpecialtySlug(toSpecialtySlug(data?.specialty ?? null))
        setSavedSpecialtySlug(toSpecialtySlug(data?.specialty ?? null))
        setGrade(data?.role ?? null)
        setLoading(false)
      })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user])

  useEffect(() => {
    if (!user) return
    supabase
      .from('notification_preferences')
      .select('email_new_conferences')
      .eq('id', user.id)
      .maybeSingle()
      .then(({ data }) => {
        // No row yet: onboarding default is on.
        setAlertsOn(data?.email_new_conferences ?? true)
      })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user])

  // Separate query so a database without the new columns yet cannot break the alerts toggle above.
  useEffect(() => {
    if (!user) return
    supabase
      .from('notification_preferences')
      .select('auto_remind_abstract, auto_remind_early_bird, auto_remind_start')
      .eq('id', user.id)
      .maybeSingle()
      .then(({ data, error }) => {
        // No row (or columns not deployed yet): everything is on by default.
        if (!error) setAutoPrefs(autoRemindPrefsFromRow(data))
      })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user])

  // Own query: a database without the email columns yet cannot break the toggles above.
  useEffect(() => {
    if (!user) return
    supabase
      .from('notification_preferences')
      .select('email_digest, email_reminders')
      .eq('id', user.id)
      .maybeSingle()
      .then(({ data, error }) => {
        if (!error) setEmailPrefs(emailPrefsFromRow(data))
      })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user])

  const handleEmailChange = async (column: EmailColumn, next: boolean) => {
    if (!user || emailBusy) return
    const previous = emailPrefs
    setEmailPrefs({ ...emailPrefs, [column]: next })
    setEmailBusy(true)
    setEmailError(null)
    const { ok } = await saveEmailPref(supabase, user.id, column, next)
    setEmailBusy(false)
    if (!ok) {
      setEmailPrefs(previous)
      setEmailError(EMAIL_ERROR)
    }
  }

  const handleAutoChange = async (column: AutoRemindColumn, next: boolean) => {
    if (!user || autoBusy) return
    const previous = autoPrefs
    setAutoPrefs({ ...autoPrefs, [column]: next })
    setAutoBusy(true)
    setAutoError(null)
    const { ok } = await saveAutoRemindPref(supabase, user.id, column, next)
    setAutoBusy(false)
    if (!ok) {
      setAutoPrefs(previous)
      setAutoError(AUTO_REMIND_ERROR)
    }
  }

  const handleAlertsChange = async (next: boolean) => {
    if (!user || alertsBusy) return
    const previous = alertsOn
    setAlertsOn(next)
    setAlertsBusy(true)
    setAlertsError(null)
    setAlertsStatus(null)
    const { ok } = await saveSpecialtyAlerts(supabase, user.id, next)
    setAlertsBusy(false)
    if (!ok) {
      setAlertsOn(previous)
      setAlertsError(SPECIALTY_ALERT_ERROR)
      return
    }
    setAlertsStatus(next ? 'New-event alerts are on.' : 'New-event alerts are off.')
  }

  const handleDeleteAccount = async () => {
    if (deleting) return
    setDeleting(true)
    setDeleteError(null)
    const { ok } = await deleteMyAccount(supabase)
    if (!ok) {
      setDeleting(false)
      setDeleteError(DELETE_ACCOUNT_ERROR)
      return
    }
    // The auth user is gone, so a server sign-out may be rejected; clear local state.
    try {
      await signOut({ scope: 'local' })
    } catch {
      // ignore: the session is already invalid
    }
    router.push('/')
    router.refresh()
  }

  const handleSave = async () => {
    if (!user) return
    if (fullName.trim().length > FULL_NAME_MAX) {
      toast.error(validateFullName(fullName) ?? 'Please check your name')
      return
    }
    setSaving(true)
    const { error } = await supabase
      .from('user_profiles')
      .update({ full_name: fullName.trim() || null, specialty: specialtySlug, role: grade })
      .eq('id', user.id)
    setSaving(false)
    if (error) {
      toast.error('Could not save your profile', { description: error.message })
      return
    }
    setSavedSpecialtySlug(specialtySlug)
    flashSaved()
    toast.success('Profile updated')
  }

  const handleSignOut = async () => {
    await signOut()
    router.push('/')
  }

  if (loading) {
    return (
      <AccountContainer className="flex items-center justify-center">
        <Loader2 className="size-6 animate-spin text-fg-subtle" />
      </AccountContainer>
    )
  }

  return (
    <AccountContainer className="max-w-[56rem]">
      <PageHeading title="Settings" subtitle="Your profile, appearance and notifications." />

      {/* Below 1024 px: a sticky, scrollable chip row */}
      <EventSectionNav sections={SETTINGS_SECTIONS} variant="chips" className="lg:hidden" />

      <div className="lg:grid lg:grid-cols-[11rem_minmax(0,40rem)] lg:gap-12">
        {/* 1024 px and up: sticky index with a clay marker that follows the section in view */}
        <aside className="hidden lg:block">
          <EventSectionNav sections={SETTINGS_SECTIONS} variant="rail" />
        </aside>

        <div className="min-w-0 space-y-8">
          <div id="profile" className={ANCHOR}>
            <AccountSection title="Profile">
              <div className="space-y-4 rounded-lg border border-border bg-surface p-5">
                <Field label="Name">
                  <Input value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Your full name" maxLength={100} autoComplete="name" />
                </Field>
                <Field label="Specialty">
                  <SpecialtyCombobox value={specialtySlug} onChange={setSpecialtySlug} />
                </Field>
                <Field label="Grade">
                  <GradeSelect value={grade} onChange={setGrade} />
                </Field>
                <div className="flex justify-end pt-1">
                  <SaveButton onClick={handleSave} saving={saving} saved={savedFlash} />
                </div>
              </div>
            </AccountSection>
          </div>

          <div id="interests" className={ANCHOR}>
            <AccountSection title="Interests and location">
              {user && <InterestsSection userId={user.id} primarySpecialty={savedSpecialtySlug} />}
            </AccountSection>
          </div>

          <div id="appearance" className={ANCHOR}>
            <AccountSection title="Appearance">
              <div className="flex items-center justify-between rounded-lg border border-border bg-surface p-5">
                <div>
                  <p className="text-[0.9375rem] font-semibold text-fg-strong">Theme</p>
                  <p className="type-small text-fg-muted">Light or dark — follows your choice, not your system setting.</p>
                </div>
                <ThemeToggle />
              </div>
            </AccountSection>
          </div>

          <div id="notifications" className={ANCHOR}>
            <AccountSection title="Notifications">
              <div className="space-y-4 rounded-lg border border-border bg-surface p-5">
                <SpecialtyAlertToggle
                  checked={alertsOn}
                  disabled={alertsBusy}
                  onChange={handleAlertsChange}
                  status={alertsStatus}
                  error={alertsError}
                />
                <Separator />
                <AutoReminderToggles prefs={autoPrefs} busy={autoBusy} onChange={handleAutoChange} error={autoError} />
                <Separator />
                <EmailToggles
                  prefs={emailPrefs}
                  status={emailStatus()}
                  isAdmin={isAdmin}
                  busy={emailBusy}
                  onChange={handleEmailChange}
                  error={emailError}
                />
                <Separator />
                <p className="type-small text-fg-muted">
                  In-app notifications for saved-event reminders and new-event alerts are on by default — see the bell icon. Emails are
                  off unless you switch them on above.
                </p>
              </div>
            </AccountSection>
          </div>

          <div id="followed-societies" className={ANCHOR}>
            <AccountSection title="Societies you follow">
              <FollowedSocietiesSection />
            </AccountSection>
          </div>

          <div id="saved-searches" className={ANCHOR}>
            <AccountSection title="Saved searches">
              {user && <SavedSearchesSection userId={user.id} />}
            </AccountSection>
          </div>

          <Separator />

          <div id="account" className={ANCHOR}>
            <AccountSection title="Account">
              <Button variant="outline" onClick={handleSignOut} className="w-full sm:w-auto">
                <LogOut className="size-4" />
                Sign out
              </Button>
            </AccountSection>
          </div>

          <Separator />

          <div id="delete-account" className={ANCHOR}>
            <AccountSection title="Delete account">
              <DeleteAccountSection onConfirm={handleDeleteAccount} error={deleteError} deleting={deleting} />
            </AccountSection>
          </div>
        </div>
      </div>
    </AccountContainer>
  )
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="space-y-1.5">
      <label className="type-mono-label text-fg-subtle">{label}</label>
      {children}
    </div>
  )
}
