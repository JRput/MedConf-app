// src/components/cpd-intro/CpdIntroPage.tsx
//
// What the CPD log does, for people who aren't signed in. Type and layout come from the homepage and About. Every line
// describes what /cpd does today: when the log changes, change this in the same commit.

import Link from 'next/link'
import { ArrowRight } from 'lucide-react'
import { Reveal } from '@/components/motion/Reveal'
import { signInHref, signUpHref } from '@/lib/auth/urls'
import s from '@/components/home/home.module.css'
import a from '@/components/about/about.module.css'

const STEPS = [
  { term: 'Log', detail: 'Save an event, and once it’s over you can add it to your log. Add anything else you’ve been to yourself.' },
  { term: 'Reflect', detail: 'Note your points, a category, your certificate and what you took away from it.' },
  { term: 'Export', detail: 'Download your calendar or appraisal year as a PDF or CSV file, ready to upload to your portfolio.' },
]

const FACTS = [
  { term: 'How many points do I need?', detail: 'The GMC doesn’t set a number. Some royal colleges ask for around 50 a year, so check with yours.' },
  { term: 'Who can see my log?', detail: 'Other members can’t see it. Please don’t include patient information.' },
]

export function CpdIntroPage() {
  return (
    <>
      <section aria-labelledby="cpd-h">
        <div className={`${s.wrap} ${a.heroIn}`}>
          <h1 id="cpd-h" className={`${s.poster} ${a.h1}`}>
            Your CPD log, <span className={a.acc}>all in one place</span>
          </h1>
          <p className={s.sub}>Keep track of the conferences and courses you attend, with your points and reflections ready for your appraisal. It&rsquo;s free.</p>
          <div className={s.ctas}>
            <Link className={s.btn} href={signUpHref('/cpd')}>
              Create a free account
              <ArrowRight aria-hidden="true" />
            </Link>
            <Link className={s.btnOut} href={signInHref('/cpd')}>
              Sign in to your log
            </Link>
          </div>
        </div>
      </section>

      <section className={a.tools} aria-labelledby="cpd-how">
        <div className={s.wrap}>
          <Reveal as="h2" id="cpd-how" className={`${s.poster} ${s.h2}`}>
            How it <span className={a.acc}>works</span>
          </Reveal>
          <dl className={a.toolList}>
            {STEPS.map((t) => (
              <div key={t.term} className={a.tool}>
                <dt>{t.term}</dt>
                <dd>{t.detail}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>

      <section className={`band-ink ${a.facts}`} aria-labelledby="cpd-facts">
        <div className={s.wrap}>
          <Reveal as="h2" id="cpd-facts" className={`${s.poster} ${s.h2}`}>
            Good to <span className={a.acc}>know</span>
          </Reveal>
          <dl className={a.factGrid}>
            {FACTS.map((f) => (
              <div key={f.term}>
                <dt>{f.term}</dt>
                <dd>{f.detail}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>
    </>
  )
}
