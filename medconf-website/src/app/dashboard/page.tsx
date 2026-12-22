// src/app/dashboard/page.tsx
'use client'

import { useEffect, useMemo, useState } from 'react'
import Link from 'next/link'
import { createSupabaseClient } from '@/lib/supabase'
import { useAuth } from '@/hooks/useAuth'
import { useSavedConferences } from '@/hooks/useSavedConferences'
import { directoryEventFromRow, type DirectoryEvent, type DirectoryEventRow } from '@/lib/directory'
import { expandSpecialtyFilter } from '@/lib/directory-query'
import { SPECIALTY_PARENTS, canonicalSpecialty } from '@/lib/taxonomy/specialties'
import { AccountContainer } from '@/components/account/AccountLayout'
import { PageHeading } from '@/components/account/PageHeading'
import { EventRowList } from '@/components/account/EventRowList'
import { Button } from '@/components/ui/button'
import { CalendarLinkCard } from '@/components/calendar/CalendarLinkCard'
import { NamePrompt } from '@/components/dashboard/NamePrompt'
import { greetingFor } from '@/lib/profile/greeting'
import { buildDashboardFeedQueries, buildEarlyBirdSoonQueries, mergeEarlyBird } from '@/lib/profile/dashboard-queries'
import { LogYourCpd } from '@/components/dashboard/LogYourCpd'
import { useAttendance } from '@/lib/cpd/use-attendance'
import { dashboardLogPrompts } from '@/lib/cpd/from-event'
import { todayIso } from '@/lib/calendar'
import { EarlyBirdSoon } from '@/components/dashboard/EarlyBirdSoon'
import { CountSuffix, DashSection } from '@/components/dashboard/DashSection'
import { FadeSwap } from '@/components/dashboard/FadeSwap'
import { NextUpCard, NEXT_UP_EDGE } from '@/components/dashboard/NextUpCard'
import { SetupCard } from '@/components/dashboard/SetupCard'
import { EmptyState } from '@/components/feedback/EmptyState'
import { pickNextUp, setupSteps } from '@/lib/profile/dashboard-home'

const DAYS_30 = 30 * 86_400_000
const DAYS_7 = 7 * 86_400_000
const DAYS_14 = 14 * 86_400_000

/** Legacy profiles may still hold a raw specialty string from the old fixed
 *  onboarding list (e.g. "Cardiology") rather than a taxonomy slug — map
 *  either shape to a parent slug so queryDirectory-style filtering works
 *  the same regardless of when the user signed up. */
function toSpecialtySlug(raw: string | null): string | null {
  if (!raw) return null
  if (SPECIALTY_PARENTS.some((p) => p.slug === raw)) return raw
  return canonicalSpecialty(raw).parent
}

export default function DashboardPage() {
  const { user } = useAuth()
  const supabase = createSupabaseClient()
  const { events: saved, loading: savedLoading, toggleSave, savedIds, savedLoaded } = useSavedConferences()

  const attendance = useAttendance()
  const [fullName, setFullName] = useState<string | null>(null)
  const [specialtySlug, setSpecialtySlug] = useState<string | null>(null)
  const [profileLoaded, setProfileLoaded] = useState(false)
  const [deadlines, setDeadlines] = useState<DirectoryEvent[]>([])
  const [newInSpecialty, setNewInSpecialty] = useState<DirectoryEvent[]>([])
  const [feedLoading, setFeedLoading] = useState(true)
  const [earlyBird, setEarlyBird] = useState<DirectoryEvent[]>([])
  const [earlyBirdLoading, setEarlyBirdLoading] = useState(true)

  useEffect(() => {
    if (!user) return

    supabase
      .from('user_profiles')
      .select('full_name, specialty')
      .eq('id', user.id)
      .maybeSingle()
      .then(({ data }) => {
        setFullName(data?.full_name ?? null)
        setSpecialtySlug(toSpecialtySlug(data?.specialty ?? null))
        setProfileLoaded(true)
      })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user])

  useEffect(() => {
    if (!profileLoaded) return
    if (!specialtySlug) {
      setDeadlines([])
      setNewInSpecialty([])
      setFeedLoading(false)
      return
    }

    const rawSpecialty = expandSpecialtyFilter([specialtySlug])
    const today = new Date().toISOString().slice(0, 10)
    const in30 = new Date(Date.now() + DAYS_30).toISOString().slice(0, 10)
    const sevenDaysAgo = new Date(Date.now() - DAYS_7).toISOString()

    setFeedLoading(true)
    const { deadlines: deadlinesQ, newInSpecialty: newQ } = buildDashboardFeedQueries(supabase, {
      specialtySlug, rawSpecialties: rawSpecialty, today, in30, sevenDaysAgo,
    })
    Promise.all([
      deadlinesQ,
      newQ,
    ]).then(([deadlineResp, newResp]: Array<{ data: unknown }>) => {
      setDeadlines(((deadlineResp.data ?? []) as DirectoryEventRow[]).map(directoryEventFromRow))
      setNewInSpecialty(((newResp.data ?? []) as DirectoryEventRow[]).map(directoryEventFromRow))
      setFeedLoading(false)
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [profileLoaded, specialtySlug])

  // Early-bird section: saved events first, then the user's specialty. Re-runs when the saved set changes.
  const savedKey = useMemo(() => Array.from(savedIds).sort((a, b) => a - b).join(','), [savedIds])
  useEffect(() => {
    if (!profileLoaded || savedLoading) return
    let cancelled = false
    const today = new Date().toISOString().slice(0, 10)
    const in14 = new Date(Date.now() + DAYS_14).toISOString().slice(0, 10)
    const { saved: savedQ, specialty: specialtyQ } = buildEarlyBirdSoonQueries(supabase, {
      specialtySlug,
      rawSpecialties: specialtySlug ? expandSpecialtyFilter([specialtySlug]) : [],
      savedIds: savedKey ? savedKey.split(',').map(Number) : [],
      today,
      in14,
    })
    Promise.all([savedQ ?? Promise.resolve({ data: [] }), specialtyQ ?? Promise.resolve({ data: [] })])
      .then(([a, b]: Array<{ data: unknown }>) => {
        if (cancelled) return
        const toEvents = (r: { data: unknown }) => ((r.data ?? []) as DirectoryEventRow[]).map(directoryEventFromRow)
        setEarlyBird(mergeEarlyBird(toEvents(a), toEvents(b)))
        setEarlyBirdLoading(false)
      })
      .catch(() => {
        if (cancelled) return
        setEarlyBird([])
        setEarlyBirdLoading(false)
      })
    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [profileLoaded, savedLoading, specialtySlug, savedKey])

  const next30Days = useMemo(() => {
    const cutoff = new Date(Date.now() + DAYS_30).toISOString().slice(0, 10)
    const today = new Date().toISOString().slice(0, 10)
    return saved
      .filter((e) => {
        const relevantDate = e.endDate ?? e.startDate
        if (!e.startDate) return false // "Date TBC" saves don't belong on a dated timeline
        return e.startDate <= cutoff && (!relevantDate || relevantDate >= today)
      })
      .sort((a, b) => (a.startDate ?? '').localeCompare(b.startDate ?? ''))
  }, [saved])

  // From my_attendable_events (archived saves included): an event is archived the night after it ends.
  const logPrompts = useMemo(
    () => (attendance.ready && !attendance.failed ? dashboardLogPrompts(attendance.events, attendance.logged, attendance.dismissed, todayIso()) : []),
    [attendance.events, attendance.ready, attendance.failed, attendance.logged, attendance.dismissed]
  )

  // Top of the page (KINETIC_PLAN §5.6): "Next up" when a saved event has a date ahead, else "Get set up".
  // The calendar step is never ticked here: this page does not load the calendar-feed token, so it cannot know.
  // savedLoaded: the saved set is empty until the first fetch returns, so without it a returning user sees "Get set up" flash.
  const topReady = profileLoaded && !savedLoading && savedLoaded
  const nextUp = useMemo(() => (topReady ? pickNextUp(saved, new Date()) : null), [topReady, saved])
  const steps = useMemo(
    () => setupSteps({ specialtySlug, savedCount: savedIds.size, calendarSubscribed: null }),
    [specialtySlug, savedIds]
  )

  const specialtyLabel = specialtySlug ? SPECIALTY_PARENTS.find((p) => p.slug === specialtySlug)?.label : null
  const hasName = !!fullName?.trim()

  return (
    <AccountContainer className="max-w-[920px]">
      <PageHeading
        title={greetingFor(fullName)}
        subtitle={
          specialtyLabel
            ? `Tracking ${specialtyLabel.toLowerCase()} and your saved events.`
            : 'Save events from the directory to start tracking them here.'
        }
      />

      {profileLoaded && !hasName && <NamePrompt />}

      <div className="space-y-10">
        <FadeSwap loading={!topReady}>
          {/* The placeholder is the Next-up card's own ink frame and about its height (stacked on a phone, one row from
              sm up), so nothing jumps from light grey to black or changes size when the card arrives. */}
          {!topReady ? (
            <div aria-hidden className={`band-ink h-[17.25rem] min-[380px]:h-[15.75rem] rounded-xl border border-border sm:h-[10.625rem] ${NEXT_UP_EDGE}`} data-testid="next-up-placeholder" />
          ) : nextUp ? (
            <NextUpCard next={nextUp} events={saved} />
          ) : (
            <SetupCard steps={steps} />
          )}
        </FadeSwap>

        <DashSection
          title="Your next 30 days"
          suffix={savedLoading ? null : <CountSuffix count={next30Days.length} noun={next30Days.length === 1 ? 'event' : 'events'} />}
          action={
            <Link href="/saved" className="type-small font-medium text-brand-text hover-fine:hover:underline">
              View all saved
            </Link>
          }
        >
          <FadeSwap loading={savedLoading}>
            <EventRowList
              events={next30Days}
              savedIds={savedIds}
              onToggleSave={(id) => toggleSave(id)}
              loading={savedLoading}
              emptyState={
                <EmptyState
                  art="calendar"
                  caption="Next 30 days"
                  title={savedIds.size > 0 ? 'No saved events in the next 30 days' : 'Your next 30 days will appear here'}
                  description={
                    savedIds.size > 0
                      ? 'Your other saved events are on the saved page.'
                      : 'Save an event and we will remind you before its abstract deadline, early-bird price and start date.'
                  }
                  action={
                    <Button variant="outline" size="sm" asChild>
                      <Link href="/conferences">Browse the directory</Link>
                    </Button>
                  }
                />
              }
            />
          </FadeSwap>
        </DashSection>

        <LogYourCpd events={logPrompts} busy={attendance.busy} onAdd={attendance.add} onDismiss={attendance.dismiss} />

        <EarlyBirdSoon
          events={earlyBird}
          savedIds={savedIds}
          onToggleSave={(id) => toggleSave(id)}
          loading={earlyBirdLoading}
        />

        {specialtySlug && (
          <DashSection
            title={`Deadlines in ${specialtyLabel}`}
            suffix={feedLoading ? null : <CountSuffix count={deadlines.length} noun={deadlines.length === 1 ? 'event' : 'events'} />}
          >
            <FadeSwap loading={feedLoading}>
              <EventRowList
                events={deadlines}
                savedIds={savedIds}
                onToggleSave={(id) => toggleSave(id)}
                loading={feedLoading}
                emptyState={
                  <EmptyState
                    art="search"
                    caption="Deadlines"
                    title="No deadlines in the next 30 days"
                    description="We'll surface them here as they approach."
                    className="p-5"
                  />
                }
              />
            </FadeSwap>
          </DashSection>
        )}

        {specialtySlug && (
          <DashSection
            title={`New in ${specialtyLabel} this week`}
            suffix={feedLoading ? null : <CountSuffix count={newInSpecialty.length} noun={newInSpecialty.length === 1 ? 'event' : 'events'} />}
          >
            <FadeSwap loading={feedLoading}>
              <EventRowList
                events={newInSpecialty}
                savedIds={savedIds}
                onToggleSave={(id) => toggleSave(id)}
                loading={feedLoading}
                emptyState={
                  <EmptyState
                    art="list"
                    caption="New this week"
                    title="Nothing new this week"
                    description="Check back soon, or browse the full directory."
                    className="p-5"
                  />
                }
              />
            </FadeSwap>
          </DashSection>
        )}

        <DashSection title="Your contributions">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-surface px-4 py-3">
            <p className="type-small text-fg-muted">Track details you added to events and events you submitted, and see what moderators decided.</p>
            <Button variant="outline" size="sm" asChild>
              <Link href="/dashboard/contributions">View your contributions</Link>
            </Button>
          </div>
        </DashSection>

        <CalendarLinkCard events={saved} />
      </div>
    </AccountContainer>
  )
}
