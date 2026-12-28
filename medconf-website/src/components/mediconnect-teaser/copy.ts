// src/components/mediconnect-teaser/copy.ts
//
// The words of the "MediConnect, coming soon" page that are lists. Plain facts about what is being built: no dates, no
// member numbers, no claim that anyone's identity is checked.

export interface TeaserStep {
  num: string
  title: string
  body: string
  fine?: string
}

export const TEASER_STEPS: readonly TeaserStep[] = [
  {
    num: '01',
    title: 'Say you’re going',
    body: 'Open an event and mark Going or Interested. It takes one tap, and one more to undo it.',
  },
  {
    num: '02',
    title: 'See who else is',
    body: 'The event page shows a total and the faces of members who have chosen to be visible.',
    fine: 'Totals show only from 3 people.',
  },
  {
    num: '03',
    title: 'Find your people',
    body: 'Filter the list by specialty and grade to find the colleagues you’d like to meet.',
  },
  {
    num: '04',
    title: 'Say hello first',
    body: 'Send someone at the same event one connect request, with a short note. They can accept or decline.',
    fine: 'You see each other’s LinkedIn, Instagram or Facebook links only once you’ve both connected. To connect, you’ll need a visible profile and at least one of those links.',
  },
]

/** The one text alternative for the whole illustration (every picture on the page is hidden from assistive tech). */
export const ILLUSTRATION_TEXT =
  'Illustration, with invented people and an invented event. You mark Going on the Oncology Congress and take a seat. ' +
  '12 colleagues who are going fill the rows around you. Filters for medical oncology and registrar pick out three of them. ' +
  'You send one of them, Sam, a short note. Sam accepts, and you can see each other’s LinkedIn links.'

export interface ControlFact {
  term: string
  detail: string
}

export const CONTROL_FACTS: readonly ControlFact[] = [
  { term: 'Members only', detail: 'Profiles and lists are never shown to signed-out visitors or search engines.' },
  { term: 'Totals from 3 people', detail: 'Going and Interested each show a number only once 3 people have chosen it. Visible members can still appear by name.' },
  { term: 'Skip an event', detail: 'Hide yourself from any one event and stay visible at the others.' },
  { term: 'Block or report anyone', detail: 'You can do either from their profile.' },
  { term: 'Kept to yourself', detail: 'Your email address, CPD log and saved events are never shown to other members.' },
]
