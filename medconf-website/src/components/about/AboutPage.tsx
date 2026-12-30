// src/components/about/AboutPage.tsx
//
// "About": who built it, the story, what it does, what it isn't, how to get in touch. Type, buttons and column come
// from the homepage's stylesheet. The one picture is the noticeboard.

import Link from 'next/link'
import { ArrowRight } from 'lucide-react'
import { Reveal } from '@/components/motion/Reveal'
import { signUpHref } from '@/lib/auth/urls'
import { CONTACT_EMAIL, SITE_NAME } from '@/lib/site'
import s from '@/components/home/home.module.css'
import a from './about.module.css'
import { FACTS, STORY, TOOLS } from './copy'
import { Noticeboard } from './Noticeboard'

export function AboutPage() {
  return (
    <>
      <section className={a.hero} aria-labelledby="about-h">
        <div className={`${s.wrap} ${a.heroIn}`}>
          <div>
            <h1 id="about-h" className={`${s.poster} ${a.h1}`}>
              Built by an NHS doctor, <span className={a.acc}>for doctors and medical students</span>
            </h1>
            <p className={s.sub}>
              {SITE_NAME} puts medical conferences and courses in one place, so planning your study leave takes a lot less work.
            </p>
            <div className={s.ctas}>
              <Link className={s.btn} href={signUpHref()}>
                Create a free account
                <ArrowRight aria-hidden="true" />
              </Link>
              <Link className={s.btnOut} href="/faq">
                Read the FAQ
              </Link>
            </div>
          </div>
          <Noticeboard />
        </div>
      </section>

      <section className={a.story} aria-labelledby="about-story">
        <div className={`${s.wrap} ${a.storyIn}`}>
          <h2 id="about-story" className={`${s.poster} ${s.h2} ${a.storyH}`}>
            Why I <span className={a.acc}>built it</span>
          </h2>
          <div>
            <ol className={a.stops}>
              {STORY.map((stop) => (
                <li key={stop.when} className={a.stop}>
                  <h3 className={a.when}>{stop.when}</h3>
                  {stop.text.map((p) => (
                    <p key={p}>{p}</p>
                  ))}
                </li>
              ))}
            </ol>
            <p className={`${s.poster} ${a.so}`}>
              So I built the place <span className={a.acc}>I&rsquo;d been looking for</span>
            </p>
          </div>
        </div>
      </section>

      <section className={a.tools} aria-labelledby="about-tools">
        <div className={s.wrap}>
          <Reveal as="h2" id="about-tools" className={`${s.poster} ${s.h2}`}>
            Everything in <span className={a.acc}>one place</span>
          </Reveal>
          <dl className={a.toolList}>
            {TOOLS.map((t) => (
              <div key={t.term} className={a.tool}>
                <dt>
                  {t.term}
                  {t.soon && <span className={a.soon}>Coming soon</span>}
                </dt>
                <dd>
                  {t.detail}
                  {t.soon && (
                    <Link className={a.more} href={t.soon.href}>
                      {t.soon.label}
                    </Link>
                  )}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      </section>

      <section className={`band-ink ${a.facts}`} aria-labelledby="about-facts">
        <div className={s.wrap}>
          <Reveal as="h2" id="about-facts" className={`${s.poster} ${s.h2}`}>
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

      <section className={a.contact} aria-labelledby="about-contact">
        <div className={`${s.wrap} ${a.contactIn}`}>
          <h2 id="about-contact" className={`${s.poster} ${s.h2}`}>
            Get in <span className={a.acc}>touch</span>
          </h2>
          <div>
            <p className={a.contactLead}>
              We&rsquo;d love to hear from you, whether you&rsquo;ve spotted a mistake, have an idea, or run an event you&rsquo;d like corrected or taken down.
            </p>
            <a className={a.mail} href={`mailto:${CONTACT_EMAIL}`}>
              {CONTACT_EMAIL}
            </a>
            <p className={a.contactMore}>
              Know an event we&rsquo;re missing? <Link href="/submit">Submit it here</Link>.
            </p>
          </div>
        </div>
      </section>
    </>
  )
}
