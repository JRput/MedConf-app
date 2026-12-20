// KINETIC T3: the public homepage pieces keep the anonymous guarantee (relative deadlines only) and read well
// with JavaScript off (the thread's steps and the three facts are plain content).
import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { InkBand } from '../home/InkBand'
import { SocietyMarquee, marqueeRepeats } from '../home/SocietyMarquee'
import { HowItWorks } from '../home/HowItWorks'
import { TeaserRows } from '../home/TeaserRows'

describe('SocietyMarquee', () => {
  const items = Array.from({ length: 10 }, (_, i) => ({ code: `SOC${i}`, count: 10 + i }))

  it('renders nothing when there are too few societies for a seamless loop', () => {
    expect(renderToStaticMarkup(<SocietyMarquee items={items.slice(0, 5)} societyCount={148} />)).toBe('')
  })

  it('labels the region and hides the duplicate copy from assistive tech', () => {
    const html = renderToStaticMarkup(<SocietyMarquee items={items} societyCount={148} />)
    expect(html).toContain('aria-label="Some of the 148 societies listed')
    expect(html.match(/<ul[^>]*aria-hidden="true"/g)).toHaveLength(1)
    // 10 items repeat twice inside each copy (>= 20 per copy), and there are two copies
    expect(html.match(/SOC3/g)).toHaveLength(4)
    // only the first repeat of the first copy is exposed to assistive tech
    expect(html.match(/<li[^>]*aria-hidden="true"/g)).toHaveLength(10 + 20)
  })

  it('repeats a short list until a copy has at least 20 items', () => {
    expect(marqueeRepeats(8)).toBe(3)
    expect(marqueeRepeats(10)).toBe(2)
    expect(marqueeRepeats(20)).toBe(1)
    expect(marqueeRepeats(35)).toBe(1)
  })

  it('has a visible pause button with aria-pressed (WCAG 2.2.2)', () => {
    const html = renderToStaticMarkup(<SocietyMarquee items={items} societyCount={148} />)
    expect(html).toMatch(/<button[^>]*aria-pressed="false"/)
    expect(html).toContain('Pause the scrolling list of societies')
  })
})

describe('TeaserRows', () => {
  it('still renders plain rows with relative meta only', () => {
    const html = renderToStaticMarkup(<TeaserRows rows={[{ id: 7, name: 'Event 7', society: 'RCGP', meta: 'closes in 5 days' }]} />)
    expect(html).toContain('href="/conferences/7"')
    expect(html).toContain('closes in 5 days')
  })
})

describe('HowItWorks', () => {
  it('shows the four steps and the three facts without JavaScript, with the page CTAs', () => {
    const html = renderToStaticMarkup(<HowItWorks sourceCount={160} eventCount={1859} />)
    for (const label of ['01 / Find', '02 / Save', '03 / Get reminded', '04 / Log CPD']) expect(html).toContain(label)
    expect(html).toContain('Search 1,859 events')
    expect(html).toContain('A free account unlocks the detail')
    expect(html).toContain('Pulled daily, from the source')
    expect(html).toContain('160 active')
    expect(html).toContain('bookings')
    expect(html).toContain('Create a free account')
    expect(html).not.toMatch(/[—–]/)
  })
})

describe('InkBand', () => {
  it('lists the rows with relative deadlines and links to the public event pages', () => {
    const html = renderToStaticMarkup(
      <InkBand
        title="Closing soon"
        note="2 deadlines in 14 days"
        rows={[
          { id: 1, name: 'First event', society: 'RCGP', meta: 'closes today', tone: 'urgent' },
          { id: 2, name: 'Second event', society: null, meta: 'closes in 5 days', tone: 'soon' },
        ]}
      />
    )
    expect(html).toContain('Closing soon')
    expect(html).toContain('2 deadlines in 14 days')
    expect(html).toContain('href="/conferences/1"')
    expect(html).toContain('closes today')
    expect(html).not.toMatch(/\d{4}-\d{2}-\d{2}/)
  })

  it('renders nothing without rows', () => {
    expect(renderToStaticMarkup(<InkBand title="Closing soon" rows={[]} />)).toBe('')
  })
})
