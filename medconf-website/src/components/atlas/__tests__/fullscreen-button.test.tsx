// The Full screen button in the Map controls toolbar: only when supported, right label. No aria-pressed: the label
// itself changes with the state (F-ATLAS-P3 L2, one signal for one state).
import * as React from 'react'
import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { AtlasControls } from '@/components/atlas/AtlasControls'

const noop = () => {}
function html(props: Partial<React.ComponentProps<typeof AtlasControls>>) {
  return renderToStaticMarkup(<AtlasControls dark={false} onZoomIn={noop} onZoomOut={noop} onReset={noop} onTheme={noop} {...props} />)
}

describe('Full screen button', () => {
  it('is not rendered by default (server render, first client render, unsupported browsers)', () => {
    expect(html({})).not.toContain('full screen')
    expect(html({ teaser: true, fullscreenSupported: false })).not.toContain('full screen')
  })
  it('renders after the reset button with the enter label and no aria-pressed', () => {
    for (const teaser of [false, true]) {
      const h = html({ teaser, fullscreenSupported: true, fullscreenActive: false })
      expect(h).toContain('aria-label="Enter full screen"')
      expect(h).toMatch(/aria-label="Enter full screen"/)
      expect(h).not.toMatch(/aria-label="Enter full screen"[^>]*aria-pressed="/)
      expect(h.indexOf('Reset view to the whole globe')).toBeLessThan(h.indexOf('Enter full screen'))
      expect(h).not.toMatch(/Enter full screen[^>]*max-sm:hidden/)
    }
  })
  it('says Exit full screen while active', () => {
    const h = html({ fullscreenSupported: true, fullscreenActive: true })
    expect(h).toMatch(/aria-label="Exit full screen"/)
    expect(h).not.toContain('Enter full screen')
  })
})
