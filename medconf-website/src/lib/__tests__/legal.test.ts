import { describe, it, expect, vi } from 'vitest'
import { renderLegal, loadLegal } from '../legal'
import { SITE_NAME, CONTACT_EMAIL } from '../site'

const RAW = `---
title: Terms of Use
last_updated: "[[PLACEHOLDER: publication date]]"
---

<!-- DRAFT NOTES hidden -->
# Terms of Use

**Last updated:** 31 October 2026

Welcome to MediCon. Write to hellomedicon@gmail.com. Run by [[PLACEHOLDER: operator name]].

| A | B |
|---|---|
| 1 | 2 |
`

describe('renderLegal', () => {
  const doc = renderLegal(RAW)
  it('strips front-matter and comments, reads title', () => {
    expect(doc.title).toBe('Terms of Use')
    expect(doc.html).not.toContain('DRAFT NOTES')
    expect(doc.html).not.toContain('title:')
  })
  it('replaces brand and email', () => {
    // SITE_NAME is now 'MediCon' (the drafts' own name), so the old "brand was replaced" negative check no longer applies.
    expect(doc.html).toContain(`Welcome to ${SITE_NAME}`)
    expect(doc.html).toContain(CONTACT_EMAIL)
  })
  it('marks placeholders visibly', () => {
    expect(doc.html).toContain('<mark data-placeholder>[[PLACEHOLDER: operator name]]</mark>')
  })
  it('marks the "Last updated" line explicitly (and only that line)', () => {
    expect(doc.html).toContain('<p class="legal-updated"><strong>Last updated:</strong> 31 October 2026</p>')
    expect(doc.html.match(/legal-updated/g)).toHaveLength(1)
    expect(renderLegal('# Title\n\nNo date here.').html).not.toContain('legal-updated')
  })
  it('wraps tables in a scroll container', () => {
    expect(doc.html).toContain('<div class="legal-table"><table>')
    expect(doc.html).toContain('</table></div>')
  })
})

describe('loadLegal', () => {
  it.each(['terms', 'privacy', 'cookies'] as const)('loads %s from the repo legal dir', slug => {
    const d = loadLegal(slug)
    expect(d.title).not.toBe('')
    expect(d.html).not.toContain('<!--')
    expect(d.html).toContain(SITE_NAME)
    expect(d.html).toContain('<p class="legal-updated"><strong>Last updated:</strong>')
  })
})

describe('renderLegal substitution', () => {
  it('substitutes the configured site name and contact email for the draft text', async () => {
    vi.resetModules()
    vi.doMock('@/lib/site', () => ({ SITE_NAME: 'ZetaConf', CONTACT_EMAIL: 'hello@zetaconf.test' }))
    const { renderLegal: render } = await import('../legal')
    const out = render(RAW)
    expect(out.html).toContain('Welcome to ZetaConf')
    expect(out.html).toContain('hello@zetaconf.test')
    expect(out.html).not.toContain('MediCon')
    expect(out.html).not.toContain('hellomedicon@gmail.com')
    vi.doUnmock('@/lib/site')
    vi.resetModules()
  })
})
