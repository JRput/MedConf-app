// F-A8 H2: in the signed-in Atlas a layer opened or closed from the keyboard appears and goes at once (emil-design-eng:
// "Never animate keyboard-initiated actions."), as the teaser already does: data-instant on the pin popup, the panel /
// phone sheet, the Near me card and the search list; mouse and touch keep today's motion. These tests cover the flag
// plumbing: buttons say "keyboard" for click detail 0, list picks for Enter, Escape always; the layers carry the
// attribute; the CSS turns it into no transition.
import * as React from 'react'
import { describe, expect, it, vi } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { renderToStaticMarkup } from 'react-dom/server'

vi.mock('@/components/ui/dropdown-menu', async () => {
  const R = await import('react')
  const pass = ({ children }: { children?: React.ReactNode }) => R.createElement(R.Fragment, null, children)
  return { DropdownMenu: pass, DropdownMenuTrigger: pass, DropdownMenuContent: pass, DropdownMenuItem: pass }
})

import { AtlasControls } from '@/components/atlas/AtlasControls'
import { AtlasPopup } from '@/components/atlas/AtlasPopup'
import { AtlasPanel } from '@/components/atlas/AtlasPanel'
import { AtlasNearMe } from '@/components/atlas/AtlasNearMe'
import { AtlasSearch } from '@/components/atlas/AtlasSearch'
import { AtlasCardContext, type AtlasCardContextValue } from '@/components/atlas/AtlasEventCard'
import { Option, useListNav } from '@/components/atlas/listbox'
import { compactAtlas, decodeAtlas } from '@/lib/atlas/data'
import { atlasView, clearedState } from '@/lib/atlas/filters'
import { GENERATED, ev, raw } from '@/lib/atlas/__tests__/fixture'

const data = decodeAtlas(compactAtlas(raw([ev({ name: 'Heart days', at: 'paris' })])), GENERATED)
const placements = atlasView(data, clearedState(), GENERATED).placements
const cityKey = [...placements.cities.keys()][0]
const ctx: AtlasCardContextValue = { data, today: GENERATED, units: 'mi', isSaved: () => false, toggleSave: () => {} }
const noop = () => {}

type El = React.ReactElement<Record<string, unknown>>
function walk(node: React.ReactNode, out: El[] = []): El[] {
  if (Array.isArray(node)) node.forEach((n) => walk(n, out))
  else if (React.isValidElement(node)) {
    out.push(node as El)
    walk((node as El).props.children as React.ReactNode, out)
  }
  return out
}
const click = (detail: number) => ({ detail }) as React.MouseEvent

describe('buttons say whether the keyboard pressed them (click detail 0)', () => {
  it('Near me, the In view list and Reset pass fromKeyboard to the page', () => {
    const calls: string[] = []
    const tree = walk(
      AtlasControls({
        dark: false,
        onNearMe: (kb) => calls.push(`near:${kb}`),
        onList: (kb) => calls.push(`list:${kb}`),
        onReset: (kb) => calls.push(`reset:${kb}`),
        onZoomIn: noop,
        onZoomOut: noop,
        onTheme: noop,
      })
    )
    const byLabel = (l: string) => tree.find((e) => e.type === 'button' && e.props['aria-label'] === l)!
    const near = tree.find((e) => e.type === 'button' && e.props['aria-haspopup'] === 'dialog')!
    for (const [btn, name] of [[near, 'near'], [byLabel('List the events in view'), 'list'], [byLabel('Reset view to the whole globe'), 'reset']] as const) {
      ;(btn.props.onClick as (e: React.MouseEvent) => void)(click(0))
      ;(btn.props.onClick as (e: React.MouseEvent) => void)(click(1))
      expect(calls.splice(0)).toEqual([`${name}:true`, `${name}:false`])
    }
  })

  it('a list option says keyboard for Enter (useListNav) and for a click with no pointer; a mouse click says pointer', () => {
    const picks: [number, boolean][] = []
    const li = Option({ id: 'x-0', index: 0, active: true, onPick: (kb) => picks.push([0, kb]), onHover: noop, children: 'A' }) as El
    ;(li.props.onClick as (e: React.MouseEvent) => void)(click(0))
    ;(li.props.onClick as (e: React.MouseEvent) => void)(click(1))
    const seen: { onKeyDown?: (e: React.KeyboardEvent) => void } = {}
    function Probe({ out }: { out: typeof seen }) {
      const nav = useListNav('x', 3, (i, kb) => picks.push([i, kb]))
      Object.assign(out, { onKeyDown: nav.onKeyDown })
      return null
    }
    renderToStaticMarkup(<Probe out={seen} />)
    seen.onKeyDown!({ key: 'Enter', preventDefault: noop } as unknown as React.KeyboardEvent)
    expect(picks).toEqual([[0, true], [0, false], [0, true]])
  })
})

describe('the layers carry data-instant only when the keyboard drove them', () => {
  const popup = (instant: boolean) =>
    renderToStaticMarkup(
      <AtlasCardContext.Provider value={ctx}>
        <AtlasPopup cityKey={cityKey} instant={instant} placements={placements} handle={null} near={null} flashEvent={null} titleRef={{ current: null }} onClose={noop} onMeasured={noop} />
      </AtlasCardContext.Provider>
    )
  const panel = (instant: boolean) =>
    renderToStaticMarkup(
      <AtlasCardContext.Provider value={ctx}>
        <AtlasPanel
          panel={{ mode: 'inview' }}
          instant={instant}
          phone={false}
          data={data}
          placements={placements}
          near={null}
          units="mi"
          inViewKeys={[cityKey]}
          flashEvent={null}
          nearFocusKey={null}
          titleRef={{ current: null }}
          onClose={noop}
          onUnits={noop}
          onRadius={noop}
          onRowActivate={noop}
          onRowHover={noop}
          onClearFilters={noop}
        />
      </AtlasCardContext.Provider>
    )
  const nearMe = (instant: boolean) => renderToStaticMarkup(<AtlasNearMe open instant={instant} data={data} panelRef={{ current: null }} onChoose={noop} onNeedsReload={noop} />)

  it.each([
    ['pin popup', 'atlas-pop', popup],
    ['panel / phone sheet', 'atlas-panel', panel],
    ['Near me card', 'atlas-consent', nearMe],
  ] as const)('%s', (_, cls, render) => {
    const tag = (html: string) => html.match(new RegExp(`<[^>]*class="${cls}[ "][^>]*>`))?.[0] ?? ''
    expect(tag(render(true))).toContain('data-instant=""')
    expect(tag(render(false))).not.toContain('data-instant')
  })

  it('the search list starts without it (a pointer may open it)', () => {
    const html = renderToStaticMarkup(<AtlasSearch data={data} placements={placements} activeText="" onPick={noop} onOpenChange={noop} closeSignal={0} />)
    expect(html.match(/<div[^>]*class="atlas-menu[^"]*"[^>]*>/)?.[0]).not.toContain('data-instant')
  })
})

describe('the page threads the flag: Escape and keyboard presses close at once, a pointer press restores motion', () => {
  const src = (f: string) => readFileSync(join(__dirname, '..', f), 'utf8')
  const app = src('AtlasApp.tsx')

  it('every layer gets the page\'s flag', () => {
    expect(app).toMatch(/<AtlasPopup[\s\S]{0,80}instant=\{instant\}/)
    expect(app).toMatch(/<AtlasPanel[\s\S]{0,80}instant=\{instant\}/)
    expect(app).toMatch(/<AtlasNearMe open=\{consentOpen\} instant=\{instant\}/)
  })

  it('Escape closes each layer as a keyboard action', () => {
    const esc = app.slice(app.indexOf("if (e.key !== 'Escape' || e.defaultPrevented) return"), app.indexOf("else if (layer === 'fullscreen')"))
    expect(esc).toContain('closeConsent(true, true)')
    expect(esc).toContain('closePopup(true, true)')
    expect(esc).toContain('closePanel(true)')
    expect(esc).toContain('exitNear(true, true)')
    expect(esc).toContain('setSearchClose(')
    const search = src('AtlasSearch.tsx')
    expect(search).toMatch(/if \(closedAt !== closeSignal\) \{\s+setClosedAt\(closeSignal\)\s+setInstant\(true\)/)
  })

  it('any pointer press on the page clears the flag (mouse and touch keep the motion)', () => {
    expect(app).toMatch(/const onDown = \(\) => setInstant\(false\)\s+document\.addEventListener\('pointerdown', onDown, true\)/)
    expect(src('AtlasSearch.tsx')).toMatch(/const onDown = \(\) => setInstant\(false\)\s+document\.addEventListener\('pointerdown', onDown, true\)/)
  })

  it('atlas.css turns data-instant into no transition on all four layers', () => {
    const css = src('atlas.css')
    for (const cls of ['atlas-pop', 'atlas-panel', 'atlas-consent', 'atlas-menu']) {
      const rule = new RegExp(`\\.${cls}\\[data-instant\\]\\[data-state\\][^{]*\\{[^}]*transition-duration: 0ms`)
      expect(css).toMatch(rule)
    }
  })
})

describe('the map\'s "keyboard input" ends with any pointer press on the page (F-A8 L6)', () => {
  it('pointerdown is listened for on the document, not only on the map container', () => {
    const map = readFileSync(join(__dirname, '..', 'AtlasMap.tsx'), 'utf8')
    expect(map).toContain("document.addEventListener('pointerdown', onPointerCapture, true)")
    expect(map).toContain("document.removeEventListener('pointerdown', onPointerCapture, true)")
    expect(map).not.toContain("container.addEventListener('pointerdown', onPointerCapture, true)")
  })
})
