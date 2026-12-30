// src/components/about/copy.ts
//
// The words of the About page. The story is the owner's own, so nothing in it may be added without asking.

export const STORY = [
  {
    when: 'Medical school',
    text: [
      'I found out about conferences by word of mouth. A friend mentioned one, or someone in the year above had been. If nobody told you, you didn’t know it was on.',
    ],
  },
  {
    when: 'Starting work as a doctor',
    text: [
      'Now I had study leave to plan and a portfolio to build. I was looking for conferences where I could submit an abstract or present a poster, because those count towards portfolio points.',
      'So I turned to Google. The results came in no useful order, and every society had its own website. Finding out who was taking abstracts, and by when, meant opening them one by one. It was easy to miss a deadline.',
    ],
  },
  {
    when: 'Specialty registrar',
    text: [
      'Conferences became about people too. I wanted to get to the ones in my specialty, meet colleagues and keep up with everything going on, while still keeping track of my CPD points.',
      'There was no simple way to see it all together, and no easy way to connect with colleagues who shared my interests.',
    ],
  },
]

export interface Tool {
  term: string
  detail: string
  /** Not open yet: shows "Coming soon" and a link to the page about it. */
  soon?: { href: string; label: string }
}

export const TOOLS: readonly Tool[] = [
  { term: 'Find', detail: 'Search conferences, courses and workshops by specialty, date, place and price, in the UK and abroad.' },
  { term: 'Plan', detail: 'Save the ones you like. You’ll get reminders before key dates, and you can add them to your own calendar.' },
  { term: 'Record', detail: 'Log what you attended with your CPD points and reflections, then export it for your portfolio or appraisal.' },
  {
    term: 'Connect',
    detail: 'See which colleagues are going to the same event, find the ones in your specialty and say hello before you get there.',
    soon: { href: '/mediconnect', label: 'See what’s coming in MediConnect' },
  },
]

export const FACTS = [
  { term: 'Listings come from organisers', detail: 'We collect them from the websites of royal colleges, faculties, societies and congresses. Events sent in by members are reviewed before they appear.' },
  { term: 'You book with the organiser', detail: 'We don’t take bookings or payments. Every event links to the organiser’s own page, so check the details there before you pay or travel.' },
  { term: 'We’re independent', detail: 'We’re not part of, or endorsed by, any college, society or organiser listed here.' },
  { term: 'Your record stays yours', detail: 'Your saved events and CPD log are private to you, and we don’t sell your personal information.' },
]

/** The list under the noticeboard: invented, labelled "Illustration". It answers what the board leaves open. */
export const EVENTS = [
  { day: '18', month: 'Mar', name: 'Acute Medicine Course', place: 'London, in person', tag: 'Saved' },
  { day: '09', month: 'Apr', name: 'Lung Congress', place: 'Manchester, hybrid', tag: 'Abstracts close in 3 days' },
  { day: '14', month: 'May', name: 'Radiotherapy Masterclass', place: 'Online', tag: 'Early bird ends 6 Feb' },
]
