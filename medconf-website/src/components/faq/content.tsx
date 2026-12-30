// src/components/faq/content.tsx
//
// The questions and answers. Every answer describes what the site does today, and agrees with /terms and /privacy: when
// a feature changes, change its answer in the same commit.

import type { ReactNode } from 'react'
import Link from 'next/link'
import { signUpHref } from '@/lib/auth/urls'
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
      { q: 'Do I need an account?', a: <p>You&rsquo;ll need one to explore the full directory and use all the features, but it&rsquo;s free. <Link href="/auth/signup">Create an account</Link>.</p> },
      { q: 'What is MediConnect?', a: <p>A new part of {SITE_NAME} that will let you see which colleagues are going to the same event and say hello before you get there. It isn&rsquo;t open yet. <Link href="/mediconnect">See what&rsquo;s coming</Link>.</p> },
    ],
  },
  {
    id: 'finding-events',
    title: 'Finding events',
    items: [
      { q: 'How do I find medical conferences in the UK?', a: <p>Start with your specialty. Our <Link href="/specialties/haematology">haematology page</Link>, for example, shows the next conferences, courses and continuing education events, and you don&rsquo;t need an account to see it. To search everything by date, place and price, <Link href={signUpHref('/conferences')}>create a free account</Link>.</p> },
      { q: 'How do I find conferences accepting abstracts or posters?', a: <p>Our <Link href="/abstract-deadlines">abstract deadlines</Link> page lists the next ones to close. With a <Link href={signUpHref('/conferences?abstractsOpen=1')}>free account</Link>, you can see them all and filter by specialty. Save one and we&rsquo;ll remind you before the deadline, where we have the date.</p> },
      { q: 'Are there free medical conferences and CPD courses?', a: <p>Yes. With a <Link href={signUpHref('/conferences?price=free')}>free account</Link>, you can filter the directory by price to see the free ones. Some are only free for a society&rsquo;s members.</p> },
    ],
  },
  {
    id: 'listings',
    title: 'Listings',
    items: [
      { q: 'Where do the events come from?', a: <p>From the public websites of royal colleges, faculties, specialist societies and international congresses. Members can also send in events we&rsquo;ve missed.</p> },
      { q: 'How often are listings checked?', a: <p>We check for events every day and recheck listings regularly, so they stay as up to date as possible.</p> },
      { q: 'What if a detail is missing or wrong?', a: <><p>Open the event&rsquo;s page, choose &ldquo;Add missing info&rdquo; and fill in what you know. If something is wrong, tell us in the Note section. A moderator checks everything before it appears. You can also email {mail}.</p><p>Organisers can change details at any time, so please check their page before you pay, submit an abstract or book travel.</p></> },
      { q: 'What does “Community” mean on a listing?', a: <p>A member sent in that event or detail. We review everything before it appears, but the organiser may not have confirmed it.</p> },
      { q: 'An event is missing. Can I add it?', a: <p>Yes, please do. <Link href="/submit">Submit the event</Link> and we&rsquo;ll review it. Your name isn&rsquo;t shown.</p> },
    ],
  },
  {
    id: 'booking',
    title: 'Booking and study leave',
    items: [
      { q: `Can I book through ${SITE_NAME}?`, a: <p>Not here, but we&rsquo;ll take you to the right place. Each event links to the organiser&rsquo;s own page, where you can book and pay. They can also help with changes, cancellations and refunds.</p> },
      { q: 'What does “Free” mean?', a: <p>The organiser lists the event, or a ticket for it, at no charge. You may still need to register, or be a member of the society.</p> },
      { q: 'Can I use study leave for a conference?', a: <p>Often, but the rules depend on your region and employer. Some only fund a conference if you&rsquo;re presenting, so check your local study leave policy before you book.</p> },
      { q: `Does ${SITE_NAME} help with study leave?`, a: <p>It helps you plan. You can compare dates, places and fees, and see what&rsquo;s coming up in your calendar. You still apply for leave and funding through your employer or training programme.</p> },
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
    title: 'CPD',
    items: [
      { q: 'How many CPD points do doctors need each year?', a: <p>The GMC doesn&rsquo;t set a number. Some royal colleges ask for around 50 a year, so check with yours. With a free account, you can keep track in your <Link href="/cpd-log">CPD log</Link>.</p> },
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
