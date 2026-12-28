// src/components/mediconnect-teaser/MediConnectTeaser.tsx
//
// The body of the public "MediConnect, coming soon" page. Static: no database, no session, no storage, no form. The
// people and the event in the pictures are invented (labelled "Illustration"). Server component; GatherMotion and
// HeroHall are the only islands.

import Link from 'next/link'
import { ArrowRight } from 'lucide-react'
import { Reveal } from '@/components/motion/Reveal'
import { signUpHref } from '@/lib/auth/urls'
import { SITE_NAME } from '@/lib/site'
import s from '@/components/home/home.module.css'
import { CONTROL_FACTS, ILLUSTRATION_TEXT, TEASER_STEPS } from './copy'
import { GatherMotion } from './GatherMotion'
import { Hall, Rows } from './Hall'
import { HeroHall } from './HeroHall'
import t from './teaser.module.css'

function Ctas() {
  return (
    <div className={s.ctas}>
      <Link className={s.btn} href={signUpHref()}>
        Create a free account
        <ArrowRight aria-hidden="true" />
      </Link>
      <Link className={s.btnOut} href="/atlas">
        Browse the Atlas
      </Link>
    </div>
  )
}

function Hero() {
  return (
    <section className={t.hero} aria-labelledby="mc-h">
      <div className={`${s.wrap} ${t.heroIn}`}>
        <div className={t.heroCopy}>
          <p className={t.status}>
            <span className="chip-bracket">MediConnect</span>
            <span className={t.soon}>Coming soon</span>
          </p>
          <h1 id="mc-h" className={`${s.poster} ${t.h1}`}>
            Know who you&rsquo;ll meet <span className={t.acc}>before you get there</span>
          </h1>
          <p className={`${s.sub} ${t.pretty}`}>
            See which colleagues are going to the same conference, and say hello before the first session. We&rsquo;re building it now.
          </p>
          <Ctas />
          <p className={t.under}>You&rsquo;ll need a free account. Already a member? There&rsquo;s nothing to do until it opens.</p>
        </div>
        <HeroHall>
          <Rows drift />
          <p className={t.podium}>
            <span>Oncology Congress</span>
            <b>13 going</b>
            <span>Illustration</span>
          </p>
        </HeroHall>
      </div>
    </section>
  )
}

function Story() {
  return (
    <section className={t.story} aria-labelledby="mc-how">
      <div className={s.wrap}>
        <Reveal as="h2" id="mc-how" className={`${s.poster} ${s.h2}`}>
          How it will <span className={t.acc}>work</span>
        </Reveal>
        <p className={t.srOnly}>{ILLUSTRATION_TEXT}</p>
        <GatherMotion className={t.stage}>
          <ol className={t.steps}>
            {TEASER_STEPS.map((step, i) => (
              <li key={step.num} className={t.step} data-step="" data-on={i === 0 ? '' : undefined}>
                <div className={t.stepText}>
                  <span className={t.num} aria-hidden="true">
                    {step.num}
                  </span>
                  <h3 className={t.stepH}>{step.title}</h3>
                  <p>{step.body}</p>
                  {step.fine && <p className={t.fine}>{step.fine}</p>}
                </div>
                <div className={t.still} data-still="" aria-hidden="true">
                  <Hall beat={(i + 1) as 1 | 2 | 3 | 4} solo />
                </div>
              </li>
            ))}
          </ol>
          <div className={t.live} data-live="" aria-hidden="true">
            <Hall beat={2} />
          </div>
        </GatherMotion>
      </div>
    </section>
  )
}

function Control() {
  return (
    <section className={`band-ink ${t.control}`} aria-labelledby="mc-control">
      <div className={s.wrap}>
        <Reveal as="h2" id="mc-control" className={`${s.poster} ${s.h2}`}>
          You decide <span className={t.acc}>who sees you</span>
        </Reveal>
        <p className={s.lede}>When MediConnect opens, your profile will start private and stay private until you choose. You can switch back at any time.</p>
        <div className={t.controlGrid}>
          <Reveal stagger className={t.badges}>
            <article className={t.badge}>
              <span className={`${t.badgeFace} ${t.badgeEmpty}`} aria-hidden="true" />
              <h3>Private</h3>
              <p className={t.badgeTag}>How everyone starts</p>
              <ul className={t.badgeLines} aria-hidden="true">
                <li />
                <li />
                <li />
              </ul>
              <p>You don&rsquo;t appear in search or on any event&rsquo;s list. If you mark Going, you still count in the total, without your name. People you&rsquo;ve already connected with can still see you.</p>
            </article>
            <article className={`${t.badge} ${t.badgeOn}`}>
              <span className={t.badgeFace} aria-hidden="true">
                You
              </span>
              <h3>Visible</h3>
              <p className={t.badgeTag}>If you choose it</p>
              <ul className={t.badgeLines} aria-hidden="true">
                <li>Registrar</li>
                <li>Medical oncology</li>
                <li>Going: Oncology Congress</li>
              </ul>
              <p>Signed-in members can find you, see your name, grade, specialty and the events you mark, and ask to connect.</p>
            </article>
          </Reveal>
          <dl className={t.facts}>
            {CONTROL_FACTS.map((f) => (
              <div key={f.term}>
                <dt>{f.term}</dt>
                <dd>{f.detail}</dd>
              </div>
            ))}
          </dl>
        </div>
      </div>
    </section>
  )
}

function Close() {
  return (
    <section className={t.close} aria-labelledby="mc-start">
      <div className={`${s.wrap} ${t.closeIn}`}>
        <div>
          <Reveal as="h2" id="mc-start" className={`${s.poster} ${s.h2}`}>
            Start with a <span className={t.acc}>free account</span>
          </Reveal>
          <p className={s.lede}>
            You&rsquo;ll need one to use MediConnect. Until then, use it to search the {SITE_NAME} directory, save events, get reminders and log your CPD.
          </p>
          <Ctas />
        </div>
        <dl className={t.limits}>
          <div>
            <dt>No chat</dt>
            <dd>MediConnect is for finding people and saying hello, not messaging.</dd>
          </div>
          <div>
            <dt>Still being built</dt>
            <dd>Features may change before launch.</dd>
          </div>
        </dl>
      </div>
    </section>
  )
}

export function MediConnectTeaser() {
  return (
    <>
      <Hero />
      <Story />
      <Control />
      <Close />
    </>
  )
}
