// src/components/faq/content.tsx
//
// The questions and answers. Every answer describes what the site does today, and agrees with /terms and /privacy: when
// a feature changes, change its answer in the same commit.

import type { ReactNode } from 'react'
import Link from 'next/link'
import { CONTACT_EMAIL, SITE_NAME } from '@/lib/site'

export interface Faq {
  q: string
  a: ReactNode
}
export interface FaqGroup {
  id: string
  title: string
  items: Faq[]
}

const mail = <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a>

export const FAQ_GROUPS: FaqGroup[] = [
  {
    id: 'getting-started',
    title: 'Getting started',
    items: [
      { q: `What is ${SITE_NAME}?`, a: <p>A directory of medical conferences, courses, workshops and CPD events in the UK and abroad. You can search them in one place, save the ones you like, get reminders and keep a log of what you attended.</p> },
      { q: 'Who is it for?', a: <p>It&rsquo;s built by an NHS doctor for doctors and medical students. Nurses, allied health professionals and anyone else with a professional interest in medical education are welcome too. You need to be 18 or over.</p> },
      { q: 'Does it cost anything?', a: <p>No, {SITE_NAME} is free to use. The events themselves may charge a fee, which you pay to the organiser.</p> },
      { q: 'Do I need an account?', a: <p>You can look around without one. You need a free account to search the full directory, save events, get reminders and use the CPD log. <Link href="/auth/signup">Create an account</Link>.</p> },
      { q: 'What is MediConnect?', a: <p>A new part of {SITE_NAME} that will let you see which colleagues are going to the same event and say hello before you get there. It isn&rsquo;t open yet. <Link href="/mediconnect">See what&rsquo;s coming</Link>.</p> },
    ],
  },
  {
    id: 'listings',
    title: 'Listings',
    items: [
      { q: 'Where do the events come from?', a: <p>From the public websites of royal colleges, faculties, specialist societies and international congresses. Members can also send in events we&rsquo;ve missed.</p> },
      { q: 'How often are listings checked?', a: <p>We look for new events every day. We re-read each event&rsquo;s own page about once a week, and more often when the event or its deadline is close. Some websites can&rsquo;t be checked as often.</p> },
      { q: 'What if a date or price is wrong?', a: <p>Organisers can change details at any time, and we sometimes get things wrong, so please check the organiser&rsquo;s page before you pay, submit an abstract or book travel. If you spot a mistake, let us know at {mail} and we&rsquo;ll look into it.</p> },
      { q: 'What does “Community” mean on a listing?', a: <p>A member sent in that event or detail. We review everything before it appears, but the organiser may not have confirmed it.</p> },
      { q: 'An event is missing. Can I add it?', a: <p>Yes, please do. <Link href="/submit">Submit the event</Link> and we&rsquo;ll review it. If an event is listed but has gaps, use &ldquo;Add missing info&rdquo; on its page. Your name isn&rsquo;t shown.</p> },
    ],
  },
  {
    id: 'booking',
    title: 'Booking and study leave',
    items: [
      { q: `Can I book through ${SITE_NAME}?`, a: <p>Not here, but we&rsquo;ll take you to the right place. Each event links to the organiser&rsquo;s own page, where you can book and pay. They can also help with changes, cancellations and refunds.</p> },
      { q: 'What does “Free” mean?', a: <p>The organiser lists the event, or a ticket for it, at no charge. You may still need to register, or be a member of the society.</p> },
      { q: 'Does it help with study leave?', a: <p>It helps you plan. You can compare dates, places and fees, and see what&rsquo;s coming up in your calendar. You still apply for leave and funding through your employer or training programme.</p> },
    ],
  },
  {
    id: 'reminders',
    title: 'Saving and reminders',
    items: [
      { q: 'What happens when I save an event?', a: <><p>It goes into your saved events and your {SITE_NAME} calendar, and we set reminders where the dates are known:</p><ul><li>the day abstracts open, and 7 days before the deadline</li><li>7 days before early-bird prices end</li><li>3 days before the event starts</li></ul><p>You can switch any of these off in <Link href="/settings">Settings</Link>.</p></> },
      { q: 'Can I see events in my own calendar?', a: <p>Yes. Add a single event to Google Calendar or Apple Calendar from its page. Or subscribe once from your <Link href="/calendar">Calendar page</Link>, and the events you save will keep appearing in your calendar app.</p> },
      { q: 'How do I stop the emails?', a: <p>Reminder emails and the Monday digest are on when you join. Turn either off in <Link href="/settings">Settings</Link>, or use the unsubscribe link in the email.</p> },
    ],
  },
  {
    id: 'cpd',
    title: 'CPD log',
    items: [
      { q: `Does ${SITE_NAME} award CPD points?`, a: <p>We don&rsquo;t award them ourselves, but we show the points the organiser lists. Whether an event counts is for you, your appraiser and your college or regulator to decide.</p> },
      { q: 'What can I keep in the log?', a: <p>The events you attended, with points, a category, a note about your certificate and your reflections. You can add events that aren&rsquo;t on {SITE_NAME} too. Please don&rsquo;t include patient information.</p> },
      { q: 'Can I use it for my portfolio or appraisal?', a: <p>Yes. Export your log as a PDF or CSV file for the year you choose, then upload it to your portfolio yourself.</p> },
    ],
  },
  {
    id: 'privacy',
    title: 'Account and privacy',
    items: [
      { q: 'Who can see my information?', a: <p>Other members can&rsquo;t see your name, email address, saved events or CPD log. We don&rsquo;t sell your personal information. The <Link href="/privacy">privacy policy</Link> has the full details.</p> },
      { q: 'How do I delete my account?', a: <p>Go to <Link href="/settings">Settings</Link> and choose Delete account. This also deletes your saved events and CPD log, so export your log first if you&rsquo;d like to keep it.</p> },
    ],
  },
  {
    id: 'organisers',
    title: 'For organisers',
    items: [
      { q: 'How do I get my event listed?', a: <p><Link href="/submit">Submit it</Link> with a link to its page. We review every event before it appears.</p> },
      { q: 'Can you correct or remove my event?', a: <p>Of course. Email {mail} with a link to the listing and tell us what you&rsquo;d like changed.</p> },
    ],
  },
]
