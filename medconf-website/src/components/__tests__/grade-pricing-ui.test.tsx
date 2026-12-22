// UX Brief E §2 UI: "Your grade" badge on the event fee table and "from £X for <grade>" on directory rows/cards.
// E2.3 substitute (signed-in screenshots are the owner's reviewer's job — no test accounts): a static fixture render
// of three real events from the tier sample — ESMO 977 (HKD), RCP 717 (GBP) and ASCO 899 (USD, a US congress).
import { describe, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import sample from '@/lib/__tests__/fixtures/tier_labels_sample.json'
import { PricingTable } from '@/components/conferences/PricingTable'
import { YourGradeBadge } from '@/components/conferences/YourGradeBadge'
import { PriceLabel } from '@/components/domain/PriceLabel'
import { EventRow } from '@/components/domain/EventRow'
import { EventCardCompact } from '@/components/domain/EventCardCompact'
import { attachHeadlines } from '@/lib/directory-source'
import type { DirectoryEvent } from '@/lib/directory'
import type { DirectoryPage } from '@/lib/directory-query'
import type { PricingTier } from '@/lib/types'

interface Row { conference_id: number; society: string; currency: string; price: number; label: string }

function tiersOf(id: number): PricingTier[] {
  return (sample as Row[])
    .filter((r) => r.conference_id === id)
    .map((r, i) => ({
      id: `${id}-${i}`,
      conference_id: id,
      tier_label: r.label,
      price_gbp: r.price,
      currency: r.currency,
      is_early_bird: false,
      early_bird_deadline: null,
    }) as unknown as PricingTier)
}

/** Label text of every rendered fee row, in order, with the rows that carry the badge marked. */
function renderedRows(html: string): { label: string; badge: boolean }[] {
  const out: { label: string; badge: boolean }[] = []
  for (const chunk of html.split('<tr').slice(1)) {
    if (/<th[\s>]/.test(chunk)) continue // header cells (not `<thead`, which now opens the continuation table)
    const badge = chunk.includes('data-your-grade="true"')
    const td = /<td[^>]*>([\s\S]*?)<\/td>/.exec(chunk)?.[1] ?? ''
    const label = (/<span>([^<]*)<\/span>/.exec(td)?.[1] ?? td.replace(/<[^>]+>/g, '')).replace(/&amp;/g, '&').trim()
    out.push({ label, badge })
  }
  return out
}

describe('E2.3 fixture render — three real events', () => {
  it('ESMO 977 (HKD, 18 tiers, tabbed): a Registrar sees "Member in Training" marked in each booking phase', () => {
    const html = renderToStaticMarkup(<PricingTable tiers={tiersOf(977)} grade="Registrar" />)
    const rows = renderedRows(html)
    // First tab (Early registration) is shown: all six rows, original order, one badge.
    expect(rows.map((r) => r.label)).toEqual([
      'ESMO Member', 'ESMO Member Developing Countries', 'ESMO Member Industry', 'ESMO Member in Training',
      'Non-Member Academia & Other (non-Industry)', 'Non-member Industry & Commercial',
    ])
    expect(rows.filter((r) => r.badge).map((r) => r.label)).toEqual(['ESMO Member in Training'])
    // The other two phases say they hold the user's grade.
    expect((html.match(/· your grade/g) ?? []).length).toBe(3)
    expect(html).toContain('Matched because the ticket says “Member in Training”.')
    expect(html).toContain('match the grade in your profile')
  })

  it('RCP 717 (GBP): a Foundation Doctor sees the member FY row AND the non-member resident-doctor row', () => {
    const rows = renderedRows(renderToStaticMarkup(<PricingTable tiers={tiersOf(717)} grade="Foundation Doctor" />))
    expect(rows.map((r) => r.label)).toEqual([
      'RCP subscribing members · FY doctors / med students', 'RCP subscribing retired members and fellows', 'Refugee doctor',
      'Standard non-member rate (allied health professionals)', 'Standard non-member rate resident doctors (incl Med students, FY, IMT, STR)',
    ])
    expect(rows.filter((r) => r.badge).map((r) => r.label)).toEqual([
      'RCP subscribing members · FY doctors / med students',
      'Standard non-member rate resident doctors (incl Med students, FY, IMT, STR)',
    ])
    const student = renderedRows(renderToStaticMarkup(<PricingTable tiers={tiersOf(717)} grade="Medical Student" />))
    expect(student.filter((r) => r.badge).map((r) => r.label)).toEqual(['RCP subscribing members · FY doctors / med students'])
    // Retired fellows and refugee doctors never match anyone.
    const consultant = renderedRows(renderToStaticMarkup(<PricingTable tiers={tiersOf(717)} grade="Consultant" />))
    expect(consultant.some((r) => r.badge)).toBe(false)
  })

  it('ASCO 899 (USD, US congress): Consultant → the physician rows; Nurse → Affiliated Health Professional', () => {
    const consultant = renderedRows(renderToStaticMarkup(<PricingTable tiers={tiersOf(899)} grade="Consultant" />))
    expect(consultant).toHaveLength(14) // nothing hidden
    expect(consultant.filter((r) => r.badge).map((r) => r.label)).toEqual([
      'Member · Physician/Scientist', 'Member · physician', 'Non-member · Physician/Scientist', 'Non-member · physician',
    ])
    const nurse = renderedRows(renderToStaticMarkup(<PricingTable tiers={tiersOf(899)} grade="Nurse" />))
    expect(nurse.filter((r) => r.badge).map((r) => r.label)).toEqual([
      'Member · Affiliated Health Professional', 'Non-member · Affiliated Health Professional',
    ])
    const registrar = renderedRows(renderToStaticMarkup(<PricingTable tiers={tiersOf(899)} grade="Registrar" />))
    expect(registrar.filter((r) => r.badge).map((r) => r.label)).toEqual(['Member · In-Training', 'Non-member · In-Training'])
    // "Early Career, Retired, or Emeritus", "Industry", "Low or Middle Income Country", "Patient Advocate": never.
  })

  it('no grade, "Other", or an unknown value: the table is exactly as before', () => {
    const plain = renderToStaticMarkup(<PricingTable tiers={tiersOf(899)} />)
    for (const g of [null, 'Other', 'Head of Department']) {
      expect(renderToStaticMarkup(<PricingTable tiers={tiersOf(899)} grade={g} />)).toBe(plain)
    }
    expect(plain).not.toContain('Your grade')
  })

  it('an event whose only grade-like tiers are ambiguous gets no badge and no intro line', () => {
    const tiers = [
      { id: 'a', tier_label: 'Members · Level 2: rheumatology specialty trainee, GP and specialty doctor · ex VAT', price_gbp: 200, currency: 'GBP' },
      { id: 'b', tier_label: 'Registration fees · Allied professional / student Member of ESHRE · Standard rate as of 31 August', price_gbp: 300, currency: 'EUR' },
      { id: 'c', tier_label: 'Full Conference £153', price_gbp: 153, currency: 'GBP' },
    ] as unknown as PricingTier[]
    for (const g of ['GP', 'Registrar', 'Medical Student', 'Allied Health', 'Consultant']) {
      const html = renderToStaticMarkup(<PricingTable tiers={tiers} grade={g} />)
      expect(html, g).not.toContain('Your grade')
    }
  })

  it('community-reported tiers are never matched', () => {
    const tiers = [
      { id: 's1', tier_label: 'Consultant', price_gbp: 300, currency: 'GBP' },
      { id: 'c1', tier_label: 'Trainee', price_gbp: 100, currency: 'GBP', fromCommunity: true },
    ] as unknown as PricingTier[]
    expect(renderToStaticMarkup(<PricingTable tiers={tiers} grade="Registrar" />)).not.toContain('Your grade')
    expect(renderToStaticMarkup(<PricingTable tiers={tiers} grade="Consultant" />)).toContain('Your grade')
  })
})

describe('YourGradeBadge — reachable without hover', () => {
  it('is a real button that controls a note (keyboard / touch), with the reason as its title', () => {
    const html = renderToStaticMarkup(<YourGradeBadge reason="Matched because the ticket says “Trainee”." />)
    expect(html).toMatch(/<button type="button" aria-expanded="false" aria-controls="([^"]+)"/)
    const id = /aria-controls="([^"]+)"/.exec(html)![1]
    expect(html).toContain(`id="${id}" role="note" hidden=""`)
    expect(html).toContain('title="Matched because the ticket says “Trainee”."')
    expect(html).toContain('Your grade')
  })
})

describe('directory "from £X for <grade>"', () => {
  const ev = (over: Partial<DirectoryEvent> = {}): DirectoryEvent => ({
    id: 1, name: 'Event', href: '/conferences/1', specialty: 'Oncology', eventType: 'conference', isFlagship: false, isOnDemand: false, isSoldOut: false,
    startDate: '2027-03-01', endDate: '2027-03-02', format: 'in_person', city: 'London', region: null, society: null, priceMin: 20, priceMax: 400,
    currency: 'GBP', cpdAccredited: false, cpdPoints: null, abstractDeadline: null, abstractDeadlineNote: null, abstractOpen: false, ...over,
  })
  const gp = { grade: 'Registrar' as const, min: 150, max: 250, currency: 'GBP', count: 2, memberMin: 150, nonMemberMin: 250 }

  it('rows and cards show the grade price instead of the overall minimum when present; unchanged otherwise', () => {
    for (const C of [EventRow, EventCardCompact]) {
      const withG = renderToStaticMarkup(<C event={ev({ gradePrice: gp })} />)
      expect(withG).toContain('for Registrar')
      expect(withG).toContain('£150')
      expect(withG).not.toContain('£20')
      expect(withG).toContain('Member from £150 · non-member from £250')
      const without = renderToStaticMarkup(<C event={ev()} />)
      expect(without).not.toContain('for Registrar')
      expect(without).toContain('£20')
    }
  })

  it('PriceLabel grade variant: exact, range and free', () => {
    expect(renderToStaticMarkup(<PriceLabel min={150} max={150} currency="GBP" forGrade="Registrar" />)).not.toContain('from')
    const range = renderToStaticMarkup(<PriceLabel min={290} max={375} currency="USD" forGrade="Registrar" />)
    expect(range).toContain('from')
    expect(range).toContain('$290')
    expect(range).toContain('for Registrar')
    expect(renderToStaticMarkup(<PriceLabel min={0} max={0} currency="GBP" forGrade="Medical Student" />)).toMatch(/Free[\s\S]*for Medical Student/)
  })

  it('E2-FX1 M1: the member / non-member figures are printed under the price, not only in the title', () => {
    const html = renderToStaticMarkup(<EventRow event={ev({ gradePrice: gp })} />)
    // Visible caption (aria-hidden; screen readers get the full sentence) …
    expect(html).toContain('<span aria-hidden="true" class="font-sans text-[0.6875rem] font-normal leading-tight text-fg-subtle">Member £150 · non-member £250</span>')
    // … and the full sentence for the title and screen readers.
    expect(html).toContain('<span class="sr-only">Member from £150 · non-member from £250</span>')
  })

  it('E2-FX1 M2 / L2: a member-only free rate never reads "Free for <grade>"', () => {
    const membersOnly = { ...gp, min: 0, max: 0, count: 1, memberMin: 0, nonMemberMin: null, memberFree: true, membersOnly: true }
    const html = renderToStaticMarkup(<EventRow event={ev({ gradePrice: membersOnly })} />)
    expect(html).toContain('Members: free')
    expect(html).not.toMatch(/>Free</)
    expect(html).not.toContain('£0')
    // Paid non-member rate + free member rate: "£102 for Registrar" with "Members free · non-member £102".
    const mixed = { ...gp, min: 102, max: 102, count: 2, memberMin: 0, nonMemberMin: 102, memberFree: true }
    const h2 = renderToStaticMarkup(<EventCardCompact event={ev({ gradePrice: mixed })} />)
    expect(h2).toContain('£102')
    expect(h2).toContain('Members free · non-member £102')
    expect(h2).not.toContain('£0')
    // A free non-member day next to paid ones: "from £149" + "Some tickets free".
    const some = { ...gp, min: 149, max: 249, count: 4, memberMin: 0, nonMemberMin: 249, memberFree: true, someFree: true }
    const h3 = renderToStaticMarkup(<EventRow event={ev({ gradePrice: some })} />)
    expect(h3).toContain('£149')
    expect(h3).toContain('Some tickets free')
    expect(h3).not.toContain('£0')
  })

  it('E2-FX2 MED-1: a member-only "from" with no non-member rate shows "Member rate"', () => {
    const memberRate = { ...gp, min: 120, max: 120, count: 1, memberMin: null, nonMemberMin: null, memberRate: true }
    const html = renderToStaticMarkup(<EventRow event={ev({ gradePrice: memberRate })} />)
    expect(html).toContain('£120')
    expect(html).toContain('>Member rate</span>')
    expect(html).toContain('Member rate (no non-member rate listed for this grade)')
  })

  it('E2-FX1 L1: a non-GBP grade price keeps the "approx. £" hint', () => {
    const eur = { ...gp, min: 255, max: 403, currency: 'EUR', memberMin: null, nonMemberMin: null, approxGbp: 215.4 }
    const html = renderToStaticMarkup(<EventRow event={ev({ currency: 'EUR', priceMin: 255, priceFromGbp: 215.4, gradePrice: eur })} />)
    expect(html).toContain('€255')
    expect(html).toContain('approx. £215')
    // GBP: no hint.
    expect(renderToStaticMarkup(<EventRow event={ev({ gradePrice: gp })} />)).not.toContain('approx.')
  })

  it('E2-FX1 L3: long grade names are shortened for the 112 px price column', () => {
    const fy = { ...gp, grade: 'Foundation Doctor' as const }
    const html = renderToStaticMarkup(<EventRow event={ev({ gradePrice: fy })} />)
    expect(html).toContain('for FY doctor')
    expect(html).not.toContain('for Foundation Doctor')
    expect(renderToStaticMarkup(<EventRow event={ev({ gradePrice: { ...gp, grade: 'Medical Student' as const } })} />)).toContain('for Med student')
  })

  const page = (ids: number[]): DirectoryPage => ({ rows: ids.map((id) => ev({ id })), total: ids.length, page: 1, pageSize: 30 })
  const fake = (data: unknown[]) => {
    const q: Record<string, unknown> = {}
    q.select = () => q
    q.in = () => q
    q.order = () => q
    q.range = () => Promise.resolve({ data, error: null })
    return { from: vi.fn(() => q) } as never
  }
  const t = (conference_id: number, tier_label: string, price_gbp: number, currency = 'GBP') => ({ conference_id, tier_label, price_gbp, currency, session_id: null })

  it('attachHeadlines adds gradePrice from the SAME tier query, only for confident matches', async () => {
    const sb = fake([
      t(1, 'Member · Trainee', 150), t(1, 'Non-member · Trainee', 250), t(1, 'Member · Consultant', 400),
      t(2, 'Members · Level 2: rheumatology specialty trainee, GP and specialty doctor', 90), t(2, 'Delegate', 300),
      t(3, 'Trainee course, on request', 20), t(3, 'Consultant', 300),
      t(4, 'Trainee', 100), t(4, 'Trainee (virtual)', 90, 'EUR'),
    ])
    const out = await attachHeadlines(sb, page([1, 2, 3, 4]), { grade: Promise.resolve('Registrar') })
    expect(out.rows[0].gradePrice).toEqual({ grade: 'Registrar', min: 150, max: 250, currency: 'GBP', count: 2, memberMin: 150, nonMemberMin: 250 })
    expect(out.rows[1].gradePrice).toBeUndefined() // ambiguous (trainee + GP)
    expect(out.rows[2].gradePrice).toBeUndefined() // on-request never counts
    expect(out.rows[3].gradePrice).toBeUndefined() // two currencies: never mixed
    expect((sb as unknown as { from: ReturnType<typeof vi.fn> }).from).toHaveBeenCalledTimes(1)
  })

  it('E2-FX1 L1: attachHeadlines gives a non-GBP grade price its pound value from the view\'s own rate', async () => {
    const eurPage: DirectoryPage = { rows: [ev({ id: 1, currency: 'EUR', priceMin: 250, priceFromGbp: 210 }), ev({ id: 2, currency: 'EUR', priceMin: 250, priceFromGbp: 210 })], total: 2, page: 1, pageSize: 30 }
    const out = await attachHeadlines(fake([
      t(1, 'Trainee', 300, 'EUR'), t(1, 'Consultant', 250, 'EUR'),
      t(2, 'Trainee', 300, 'EUR'), t(2, 'Consultant', 200, 'GBP'), // mixed currencies: the view's £ value is another money
    ]), eurPage, { grade: 'Registrar' })
    expect(out.rows[0].gradePrice?.approxGbp).toBeCloseTo(252, 5)
    expect(out.rows[1].gradePrice?.approxGbp).toBeUndefined()
  })

  it('no grade, "Other", or a failed grade read: no gradePrice', async () => {
    const data = [t(1, 'Trainee', 100)]
    for (const grade of [undefined, null, 'Other' as const, Promise.reject(new Error('profile down'))]) {
      const out = await attachHeadlines(fake(data), page([1]), { grade })
      expect(out.rows[0].gradePrice).toBeUndefined()
    }
  })

  it('a truncated last event (row cap) never gets a grade price', async () => {
    const data = Array.from({ length: 1000 }, (_, i) => t(i < 999 ? 1 : 2, 'Trainee', 100))
    const out = await attachHeadlines(fake(data), page([1, 2]), { grade: 'Registrar' })
    expect(out.rows[0].gradePrice?.min).toBe(100)
    expect(out.rows[1].gradePrice).toBeUndefined()
  })
})
