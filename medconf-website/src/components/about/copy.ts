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
      'After that it was Google. The results came in no useful order, and every society had its own website. Comparing dates, fees and abstract deadlines meant opening them one by one.',
    ],
  },
  {
    when: 'Specialty registrar',
    text: [
      'By now I had study leave to plan and a portfolio to keep up to date. The events were out there, but there was still no simple way to see them together, keep track of the ones I liked and record the ones I’d been to.',
    ],
  },
]

export const TOOLS = [
  { term: 'Find', detail: 'Search conferences, courses and workshops by specialty, date, place and price, in the UK and abroad.' },
  { term: 'Plan', detail: 'Save the ones you like. You’ll get reminders before key dates, and you can add them to your own calendar.' },
  { term: 'Record', detail: 'Log what you attended with your CPD points and reflections, then export it for your portfolio or appraisal.' },
]

export const FACTS = [
  { term: 'Listings come from organisers', detail: 'We collect them from the websites of royal colleges, faculties, societies and congresses. Events sent in by members are reviewed before they appear.' },
  { term: 'You book with the organiser', detail: 'We don’t take bookings or payments. Every event links to the organiser’s own page, so check the details there before you pay or travel.' },
  { term: 'We’re independent', detail: 'We’re not part of, or endorsed by, any college, society or organiser listed here.' },
  { term: 'Your record stays yours', detail: 'Your saved events and CPD log are private to you, and we don’t sell your personal information.' },
]

/** The picture's loose notes and list: invented, labelled "Illustration". */
export const NOTES = [
  { from: 'In the mess', text: '“Isn’t there a good course in March?”' },
  { from: 'Poster by the lift', text: 'Abstracts closed last week' },
  { from: 'Google', text: 'Page 4, last year’s dates' },
  { from: 'Group chat', text: '“Anyone got the link?”' },
]

export const EVENTS = [
  { day: '18', month: 'Mar', name: 'Oncology Congress', place: 'London, in person', tag: 'Abstracts close in 3 days' },
  { day: '09', month: 'Apr', name: 'Lung Cancer Study Day', place: 'Salford, hybrid', tag: 'Early bird ends 6 Feb' },
  { day: '14', month: 'May', name: 'Radiotherapy Masterclass', place: 'Online', tag: 'Saved' },
]
