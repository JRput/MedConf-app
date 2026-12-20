// src/components/home/HowItWorks.tsx
//
// "How it works" as THE THREAD: four steps joined by one line that draws as you scroll (ThreadSteps), then the
// three plain facts that are easy to get wrong about this product (a free account unlocks the detail; listings
// are pulled daily from the organisers' own sites; we don't take bookings) and the page's one pair of CTAs.
// Alerts are in-app only; see CLAUDE.md §5 "Email notifications". Server component; ThreadSteps is the island.

import Link from 'next/link'
import { Button } from '@/components/ui/button'
import { PRESS } from '@/components/community/press'
import { signInHref, signUpHref } from '@/lib/auth/urls'
import { SITE_NAME } from '@/lib/site'
import { BigHeading } from './BigHeading'
import { ThreadSteps, type ThreadStep } from './ThreadSteps'

export function HowItWorks({ sourceCount, eventCount }: { sourceCount: number | null; eventCount: number }) {
  const steps: ThreadStep[] = [
    {
      label: '01 / Find',
      title: `Search ${eventCount.toLocaleString('en-GB')} events`,
      body: 'Filter by specialty, place, date and price.',
      example: 'Example: oncology, UK, spring',
    },
    {
      label: '02 / Save',
      title: 'Keep a shortlist',
      body: 'Saving an event sets its reminders for you.',
      example: 'Saved. Reminders set.',
    },
    {
      label: '03 / Get reminded',
      title: 'Never miss a deadline',
      body: 'Abstract deadlines, early-bird prices and start dates.',
      example: 'Reminder: abstracts close in 3 days',
    },
    {
      label: '04 / Log CPD',
      title: 'Record it for appraisal',
      body: 'Points, reflections, and PDF or CSV export.',
      example: 'Attended. Added to your CPD log.',
    },
  ]

  const facts = [
    {
      title: 'A free account unlocks the detail',
      body: 'Registered users search the full directory, see fees, CPD points and abstract deadlines, save events to a personal calendar and get in-app alerts for their specialty.',
    },
    {
      title: 'Pulled daily, from the source',
      body: `Every listing is scraped from the organiser's own site, across ${sourceCount ? `${sourceCount} active` : 'our registered'} royal college, faculty and society feeds, re-checked each morning. Past events are archived, not left to rot.`,
    },
    {
      title: 'We don’t take bookings',
      body: `${SITE_NAME} has nothing to sell you. Details are shown as the organiser published them, and every event links straight out to the organiser to register.`,
    },
  ]

  return (
    <section aria-labelledby="how-it-works" className="border-t border-border py-16 sm:py-20">
      <div className="max-w-5xl">
        <BigHeading id="how-it-works" title="How it works" suffix="One thread, start to finish" />
        <p className="mt-3 max-w-[56ch] text-[1.0625rem] leading-relaxed text-fg-muted">
          From finding the right course to logging the CPD afterwards.
        </p>

        <div className="mt-10">
          <ThreadSteps steps={steps} />
        </div>

        <div className="mt-14 grid gap-x-10 gap-y-7 border-t border-border-subtle pt-8 sm:grid-cols-3">
          {facts.map((fact) => (
            <div key={fact.title}>
              <h3 className="type-h3 text-fg-strong">{fact.title}</h3>
              <p className="mt-2 text-[0.875rem] leading-relaxed text-fg-muted">{fact.body}</p>
            </div>
          ))}
        </div>

        <div className="mt-10 flex flex-wrap items-center gap-3">
          <Button size="lg" className={PRESS} asChild>
            <Link href={signUpHref()}>Create a free account</Link>
          </Button>
          <Button size="lg" variant="outline" className={PRESS} asChild>
            <Link href={signInHref()}>Sign in</Link>
          </Button>
        </div>
      </div>
    </section>
  )
}
