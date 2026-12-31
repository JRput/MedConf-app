// src/components/faq/FaqPage.tsx
//
// "FAQ": questions in groups, with a list of the groups beside them. Each question is a native <details>, so it works
// without scripts, by keyboard and with the browser's own page search.

import { Plus } from 'lucide-react'
import { CONTACT_EMAIL } from '@/lib/site'
import s from '@/components/home/home.module.css'
import f from './faq.module.css'
import { FAQ_GROUPS } from './content'

export function FaqPage() {
  return (
    <div className={`${s.wrap} ${f.page}`}>
      <header className={f.head}>
        <h1 className={`${s.poster} ${f.h1}`}>
          Your questions, <span className={f.acc}>answered</span>
        </h1>
      </header>
      <div className={f.grid}>
        <nav className={f.nav} aria-label="FAQ topics">
          <ul>
            {FAQ_GROUPS.map((g) => (
              <li key={g.id}>
                <a href={`#${g.id}`}>{g.title}</a>
              </li>
            ))}
          </ul>
        </nav>
        <div>
          {FAQ_GROUPS.map((g, gi) => (
            <section key={g.id} id={g.id} className={f.group} aria-labelledby={`${g.id}-h`}>
              <h2 id={`${g.id}-h`} className={f.h2}>
                {g.title}
              </h2>
              {g.items.map((item, i) => (
                <details key={item.q} className={f.item} open={gi === 0 && i === 0}>
                  <summary>
                    <h3>{item.q}</h3>
                    <Plus aria-hidden="true" />
                  </summary>
                  <div className={f.answer}>{item.a}</div>
                </details>
              ))}
            </section>
          ))}
          <section className={f.more} aria-labelledby="faq-more">
            <h2 id="faq-more">Can&rsquo;t find your answer?</h2>
            <p>
              Email us at <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a> and we&rsquo;ll be happy to help.
            </p>
          </section>
        </div>
      </div>
    </div>
  )
}
