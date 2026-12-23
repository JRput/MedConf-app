'use client'

/* ---------------------------------------------------------------------------------------
   src/components/home/RouteGlobe.tsx

   Route globe for the homepage hero. Canvas 2D port of "Route Globe" by ham7a311 (Hamza Al-Bulushi),
   https://github.com/ham7a311/Vitrine (src/registry/maps/route-globe), found through 21st.dev. MIT licence:

   MIT License. Copyright (c) 2026 Hamza Al-Bulushi
   Permission is hereby granted, free of charge, to any person obtaining a copy of this
   software and associated documentation files (the "Software"), to deal in the Software
   without restriction, including without limitation the rights to use, copy, modify, merge,
   publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons
   to whom the Software is furnished to do so, subject to the following conditions:
   The above copyright notice and this permission notice shall be included in all copies or
   substantial portions of the Software.
   THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED,
   INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR
   PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE
   FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
   OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
   DEALINGS IN THE SOFTWARE.

   Land mask: 1-degree grid from Natural Earth 1:110m (public domain), run-length encoded, taken from the same
   component (globe-land.ts). Changes for MediCon (ported via homepage mockup E): no three.js / no React render
   loop, no atmosphere glow, colours from CSS tokens (home.module.css .globe), a London hub + example congress
   cities, batched drawing, a "cap" framing on phones, pauses off-screen, when the tab is hidden and with the
   page's "Pause motion" control, and a single static frame under reduced motion.

   Loaded after first paint as its own chunk (HeroGlobe: next/dynamic, ssr: false). Nothing here touches React
   state while it animates: one requestAnimationFrame loop draws straight to the canvas.
   --------------------------------------------------------------------------------------- */

import * as React from 'react'
import { homeMotion } from '@/lib/home/pause'
import type { GlobePlace } from '@/lib/home/globe'
import { decodeLand } from './globe-land'
import s from './home.module.css'

const GW = 360
const GH = 180
const RAD = Math.PI / 180
const SEG = 40

type Vec = [number, number, number]

let grid: Uint8Array | null = null
const landAt = (lon: number, lat: number) => {
  grid ??= decodeLand()
  const col = Math.min(GW - 1, Math.max(0, Math.floor((((lon + 180) % 360) + 360) % 360)))
  const row = Math.min(GH - 1, Math.max(0, Math.floor(90 - lat)))
  return grid[row * GW + col]
}
const toVec = (lon: number, lat: number): Vec => {
  const l = lon * RAD
  const p = lat * RAD
  return [Math.cos(p) * Math.sin(l), Math.sin(p), Math.cos(p) * Math.cos(l)]
}
const dotCache = new Map<number, Float32Array>()
/** Fibonacci-sphere samples that fall on land (ice excluded), as packed x,y,z. */
const landDots = (n: number) => {
  const hit = dotCache.get(n)
  if (hit) return hit
  const out: number[] = []
  const golden = Math.PI * (3 - Math.sqrt(5))
  for (let i = 0; i < n; i++) {
    const y = 1 - (2 * (i + 0.5)) / n
    const r = Math.sqrt(1 - y * y)
    const a = i * golden
    const x = Math.cos(a) * r
    const z = Math.sin(a) * r
    const c = landAt(Math.atan2(x, z) / RAD, Math.asin(y) / RAD)
    if (c && c !== 7) out.push(x, y, z)
  }
  const arr = new Float32Array(out)
  dotCache.set(n, arr)
  return arr
}
const slerp = (a: Vec, b: Vec, t: number): Vec => {
  const d = Math.max(-1, Math.min(1, a[0] * b[0] + a[1] * b[1] + a[2] * b[2]))
  const w = Math.acos(d)
  if (w < 1e-6) return a
  const sw = Math.sin(w)
  const ka = Math.sin((1 - t) * w) / sw
  const kb = Math.sin(t * w) / sw
  return [a[0] * ka + b[0] * kb, a[1] * ka + b[1] * kb, a[2] * ka + b[2] * kb]
}

interface Colours {
  land: string
  arc: string
  head: string
  hub: string
  label: string
  edge: string
  boost: number
  mono: string
}

export default function RouteGlobe({ hub, places, tipClassName }: { hub: GlobePlace; places: GlobePlace[]; tipClassName?: string }) {
  const canvasRef = React.useRef<HTMLCanvasElement | null>(null)
  const tipRef = React.useRef<HTMLSpanElement | null>(null)

  React.useEffect(() => {
    const cv = canvasRef.current
    const host = cv?.parentElement
    const ctx = cv?.getContext('2d')
    if (!cv || !host || !ctx) return
    const tip = tipRef.current

    const reducedMq = window.matchMedia('(prefers-reduced-motion: reduce)')
    const reduced = () => reducedMq.matches
    const paused = () => homeMotion.isPaused()

    const H = toVec(hub.lon, hub.lat)
    const routes = places.map((p, i) => ({ p, v: toVec(p.lon, p.lat), off: i / places.length }))
    const TILT = 18 * RAD
    const st = { yaw: hub.lon * RAD - 0.35, tilt: TILT, vy: 0, vt: 0, drag: false, px: 0, py: 0, last: 0, idle: 0 }
    let W = 0
    let Hh = 0
    let dpr = 1
    let raf = 0
    let visible = false
    let col: Colours | null = null
    let dots: Float32Array = new Float32Array()
    const t0 = performance.now()
    const pins: Array<{ p: GlobePlace; x: number; y: number; front: boolean }> = []

    const readColours = () => {
      const cs = getComputedStyle(host)
      const g = (n: string, f: string) => cs.getPropertyValue(n).trim() || f
      col = {
        land: g('--g-land', '#0f766e'),
        arc: g('--g-arc', '#0f766e'),
        head: g('--g-head', '#121110'),
        hub: g('--g-hub', '#a8461f'),
        label: g('--g-label', '#5f5a50'),
        edge: g('--g-edge', 'rgba(31,29,25,.1)'),
        boost: parseFloat(g('--g-boost', '1')) || 1,
        mono: g('--font-mono-jb', 'ui-monospace') || 'ui-monospace',
      }
    }
    const size = () => {
      dpr = Math.min(window.devicePixelRatio || 1, 2)
      W = host.clientWidth
      Hh = host.clientHeight
      cv.width = Math.max(1, Math.round(W * dpr))
      cv.height = Math.max(1, Math.round(Hh * dpr))
      dots = landDots(W < 480 ? 14000 : 26000)
    }
    // Phones: a cap of the globe rising from the bottom edge. Elsewhere the whole globe, contained.
    const frame = () => {
      if (W < 560 && window.innerWidth < 768) {
        const r = W * 0.6
        return { r, cx: W / 2, cy: r + Hh * 0.16 }
      }
      const r = Math.min(W, Hh) * 0.43
      return { r, cx: W / 2, cy: Hh / 2 }
    }
    type F = ReturnType<typeof frame>
    const proj = (v: Vec, lift: number, f: F, cy_: number, sy: number, ct: number, stt: number) => {
      const [x, y, z] = v
      const x1 = x * cy_ - z * sy
      const z1 = x * sy + z * cy_
      const y2 = y * ct - z1 * stt
      const z2 = y * stt + z1 * ct
      return { x: f.cx + x1 * f.r * lift, y: f.cy - y2 * f.r * lift, z: z2 }
    }

    const draw = (now: number) => {
      if (!col) readColours()
      const c = col as Colours
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      ctx.clearRect(0, 0, W, Hh)
      const f = frame()
      const { r, cx, cy } = f
      const cy_ = Math.cos(st.yaw)
      const sy = Math.sin(st.yaw)
      const ct = Math.cos(st.tilt)
      const stt = Math.sin(st.tilt)
      // rim: one hairline, no glow
      ctx.globalAlpha = 1
      ctx.strokeStyle = c.edge
      ctx.lineWidth = 1
      ctx.beginPath()
      ctx.arc(cx, cy, r + 0.5, 0, Math.PI * 2)
      ctx.stroke()
      // land dots: the far side faint, the near side in four depth bands (brighter toward the middle)
      const bst = c.boost
      const dot = Math.max(1.1, r / 170) * bst
      const bands: number[][] = [[], [], [], [], []]
      for (let i = 0; i < dots.length; i += 3) {
        const x = dots[i]
        const y = dots[i + 1]
        const z = dots[i + 2]
        const x1 = x * cy_ - z * sy
        const z1 = x * sy + z * cy_
        const y2 = y * ct - z1 * stt
        const z2 = y * stt + z1 * ct
        const px = cx + x1 * r
        const py = cy - y2 * r
        if (px < -4 || px > W + 4 || py < -4 || py > Hh + 4) continue
        bands[z2 < 0 ? 0 : 1 + Math.min(3, Math.floor(z2 * 4))].push(px, py, z2)
      }
      ctx.fillStyle = c.land
      for (let b = 0; b < 5; b++) {
        const a = bands[b]
        ctx.globalAlpha = b === 0 ? 0.08 * bst : Math.min(1, (0.3 + 0.17 * b) * (1 + (bst - 1) * 0.5))
        for (let k = 0; k < a.length; k += 3) {
          const sz = b === 0 ? dot * 0.7 : dot * (0.7 + 0.3 * a[k + 2])
          ctx.fillRect(a[k] - sz / 2, a[k + 1] - sz / 2, sz, sz)
        }
      }
      const t = (now - t0) / 1000
      const still = reduced()
      pins.length = 0
      ctx.lineCap = 'round'
      for (const rt of routes) {
        const ang = Math.acos(Math.max(-1, Math.min(1, H[0] * rt.v[0] + H[1] * rt.v[1] + H[2] * rt.v[2])))
        const lift = 0.04 + Math.min(ang, 1.6) * 0.085
        const pts = []
        for (let k = 0; k <= SEG; k++) {
          const u = k / SEG
          pts.push(proj(slerp(H, rt.v, u), 1 + Math.sin(Math.PI * u) * lift, f, cy_, sy, ct, stt))
        }
        const hid = (p: { x: number; y: number; z: number }) => p.z < 0 && Math.hypot(p.x - cx, p.y - cy) < r
        ctx.strokeStyle = c.arc
        ctx.lineWidth = 1.1
        for (const pass of [true, false]) {
          ctx.globalAlpha = pass ? 0.07 : 0.42
          ctx.beginPath()
          for (let k = 0; k < SEG; k++) {
            const a = pts[k]
            const b = pts[k + 1]
            if (hid(a) !== pass) continue
            ctx.moveTo(a.x, a.y)
            ctx.lineTo(b.x, b.y)
          }
          ctx.stroke()
        }
        // comet: bright head, fading tail; each route has its own phase
        const ph = still ? 0.999 : (t / 3.8 + rt.off) % 1
        const run = Math.min(1, ph / 0.7)
        const head = Math.floor(run * SEG)
        ctx.strokeStyle = c.head
        ctx.lineWidth = 2
        for (let k = Math.max(0, head - 9); k < head; k++) {
          const a = pts[k]
          const b = pts[k + 1]
          if (hid(a)) continue
          ctx.globalAlpha = (1 - (head - k) / 9) * (still ? 0.5 : 0.95)
          ctx.beginPath()
          ctx.moveTo(a.x, a.y)
          ctx.lineTo(b.x, b.y)
          ctx.stroke()
        }
        const end = pts[SEG]
        const front = end.z > 0
        pins.push({ p: rt.p, x: end.x, y: end.y, front })
        if (front) {
          ctx.globalAlpha = 1
          ctx.fillStyle = c.arc
          ctx.beginPath()
          ctx.arc(end.x, end.y, Math.max(1.8, r / 110), 0, Math.PI * 2)
          ctx.fill()
          if (!still && ph > 0.7) {
            const k = (ph - 0.7) / 0.3
            ctx.globalAlpha = 1 - k
            ctx.strokeStyle = c.arc
            ctx.lineWidth = 1.2
            ctx.beginPath()
            ctx.arc(end.x, end.y, 3 + k * 14, 0, Math.PI * 2)
            ctx.stroke()
          }
        }
      }
      const h = proj(H, 1, f, cy_, sy, ct, stt)
      if (h.z > 0) {
        ctx.globalAlpha = 1
        ctx.fillStyle = c.hub
        ctx.beginPath()
        ctx.arc(h.x, h.y, Math.max(2.6, r / 70), 0, Math.PI * 2)
        ctx.fill()
        ctx.globalAlpha = still ? 0.6 : 0.45 + 0.45 * Math.sin(t * 2.4)
        ctx.strokeStyle = c.hub
        ctx.lineWidth = 1.2
        ctx.beginPath()
        ctx.arc(h.x, h.y, Math.max(6, r / 30), 0, Math.PI * 2)
        ctx.stroke()
      }
      if (r > 150) drawLabels(c, h.z > 0 ? h : null, Math.max(6, r / 30))
      ctx.globalAlpha = 1
    }

    // Labels: every city on the near side gets its name, and no two names (or a name and London's) ever overlap.
    // Greedy placement in rank order (the places arrive sorted by event count): each name tries the spot right of its
    // pin, then 16 directions at growing distances; a name set away from its pin gets a hairline leader. The spot a
    // name used last frame is tried first, so names stay put while the globe turns. A name with no free spot (only on a
    // crowded small globe) is left out for that frame.
    const LABEL_H = 11
    const PAD = 3
    const slot = new Map<string, number>()
    const CANDS: Array<[number, number]> = (() => {
      const out: Array<[number, number]> = [[0, 0]]
      for (const d of [16, 30, 46, 64, 84, 106]) {
        for (let k = 0; k < 16; k++) {
          const a = (k / 16) * Math.PI * 2
          out.push([Math.cos(a) * d, Math.sin(a) * d])
        }
      }
      return out
    })()
    type Box = { x: number; y: number; w: number; h: number }
    const hit = (a: Box, b: Box) =>
      a.x < b.x + b.w + PAD && b.x < a.x + a.w + PAD && a.y < b.y + b.h + PAD && b.y < a.y + a.h + PAD
    const drawLabels = (c: Colours, hubPt: { x: number; y: number } | null, hubRing: number) => {
      const boxes: Box[] = []
      ctx.font = `600 11px ${c.mono}, ui-monospace, monospace`
      if (hubPt) {
        const w = ctx.measureText(hub.name.toUpperCase()).width
        const hb = { x: hubPt.x - w - hubRing - 4, y: hubPt.y - hubRing - LABEL_H - 2, w, h: LABEL_H }
        boxes.push(hb, { x: hubPt.x - hubRing, y: hubPt.y - hubRing, w: hubRing * 2, h: hubRing * 2 })
        ctx.globalAlpha = 1
        ctx.fillStyle = c.hub
        ctx.fillText(hub.name.toUpperCase(), hb.x, hb.y + LABEL_H - 1)
      }
      const front = pins.filter((q) => q.front)
      // every pin dot is an obstacle for every name
      for (const q of front) boxes.push({ x: q.x - 3, y: q.y - 3, w: 6, h: 6 })
      ctx.font = `500 11px ${c.mono}, ui-monospace, monospace`
      for (const q of front) {
        const text = q.p.name.toUpperCase()
        const w = ctx.measureText(text).width
        const at = (i: number): Box => {
          const [dx, dy] = CANDS[i]
          if (i === 0) return { x: q.x + 7, y: q.y - LABEL_H / 2, w, h: LABEL_H }
          // the box sits on the far side of the offset point, so the leader meets its nearest edge
          const bx = dx >= 0 ? q.x + dx : q.x + dx - w
          return { x: bx, y: q.y + dy - LABEL_H / 2, w, h: LABEL_H }
        }
        const fits = (b: Box) =>
          b.x >= 2 && b.y >= 2 && b.x + b.w <= W - 2 && b.y + b.h <= Hh - 2 && !boxes.some((o) => hit(b, o))
        const prev = slot.get(text)
        let pick = prev !== undefined && fits(at(prev)) ? prev : -1
        for (let i = 0; pick < 0 && i < CANDS.length; i++) if (fits(at(i))) pick = i
        if (pick < 0) continue
        slot.set(text, pick)
        const b = at(pick)
        boxes.push(b)
        if (pick > 0) {
          const ex = Math.max(b.x, Math.min(q.x, b.x + b.w))
          const ey = b.y + b.h / 2
          ctx.globalAlpha = 0.45
          ctx.strokeStyle = c.label
          ctx.lineWidth = 0.75
          ctx.beginPath()
          ctx.moveTo(q.x, q.y)
          ctx.lineTo(ex, ey)
          ctx.stroke()
        }
        ctx.globalAlpha = 0.9
        ctx.fillStyle = c.label
        ctx.fillText(text, b.x, b.y + LABEL_H - 1)
      }
    }

    const tick = (now: number) => {
      raf = 0
      if (!visible || document.hidden || reduced() || paused()) return
      const dt = st.last ? Math.min(0.05, (now - st.last) / 1000) : 0.016
      st.last = now
      if (!st.drag) {
        st.yaw += st.vy * dt
        st.tilt += st.vt * dt
        st.vy *= Math.pow(0.05, dt)
        st.vt *= Math.pow(0.05, dt)
        if (now - st.idle > 2500) st.yaw += dt * 0.07
        st.tilt = Math.max(-0.9, Math.min(0.9, st.tilt + (TILT - st.tilt) * Math.min(1, dt * 0.4)))
      }
      draw(now)
      raf = requestAnimationFrame(tick)
    }
    /** Run the loop when it may run; otherwise paint one still frame. */
    const start = () => {
      if (reduced() || paused()) {
        cancelAnimationFrame(raf)
        raf = 0
        draw(performance.now())
        return
      }
      if (!raf && visible && !document.hidden) {
        st.last = 0
        raf = requestAnimationFrame(tick)
      }
    }

    // Drag to turn (pointer capture so the drag survives leaving the canvas); hover shows a city's name (mouse only).
    const onDown = (e: PointerEvent) => {
      if (st.drag) return // multi-touch: ignore a second pointer
      cv.setPointerCapture(e.pointerId)
      st.drag = true
      st.px = e.clientX
      st.py = e.clientY
      st.vy = 0
      st.vt = 0
      host.dataset.dragging = ''
      if (tip) tip.hidden = true
    }
    const onMove = (e: PointerEvent) => {
      const f = frame()
      if (st.drag) {
        const dx = e.clientX - st.px
        const dy = e.clientY - st.py
        st.px = e.clientX
        st.py = e.clientY
        st.yaw -= dx / f.r
        st.tilt = Math.max(-0.9, Math.min(0.9, st.tilt + dy / f.r))
        st.vy = (-dx / f.r) * 30
        st.vt = (dy / f.r) * 30
        st.idle = performance.now()
        if (reduced() || paused()) draw(performance.now())
        return
      }
      if (!tip || e.pointerType !== 'mouse') return
      const b = cv.getBoundingClientRect()
      const x = e.clientX - b.left
      const y = e.clientY - b.top
      let best: (typeof pins)[number] | null = null
      let bd = 18
      for (const p of pins) {
        if (!p.front) continue
        const d = Math.hypot(p.x - x, p.y - y)
        if (d < bd) {
          bd = d
          best = p
        }
      }
      if (best) {
        tip.textContent = best.p.name
        tip.style.transform = `translate(${best.x}px, ${best.y}px)`
        tip.hidden = false
      } else tip.hidden = true
    }
    const onUp = () => {
      st.drag = false
      st.idle = performance.now()
      delete host.dataset.dragging
    }
    const onLeave = () => {
      if (tip) tip.hidden = true
    }
    cv.addEventListener('pointerdown', onDown)
    cv.addEventListener('pointermove', onMove)
    cv.addEventListener('pointerup', onUp)
    cv.addEventListener('pointercancel', onUp)
    cv.addEventListener('pointerleave', onLeave)

    const ro = new ResizeObserver(() => {
      size()
      draw(performance.now())
    })
    ro.observe(host)
    const io = new IntersectionObserver(
      ([e]) => {
        visible = e.isIntersecting
        if (visible) start()
      },
      { rootMargin: '80px' }
    )
    io.observe(host)
    const onVis = () => {
      if (!document.hidden) start()
    }
    document.addEventListener('visibilitychange', onVis)
    const onMotion = () => start()
    reducedMq.addEventListener('change', onMotion)
    const unsub = homeMotion.subscribe(onMotion)
    // Theme switch (next-themes toggles .dark on <html>): re-read the colours.
    const mo = new MutationObserver(() => {
      readColours()
      draw(performance.now())
    })
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] })

    size()
    draw(performance.now())
    start()

    return () => {
      cancelAnimationFrame(raf)
      ro.disconnect()
      io.disconnect()
      mo.disconnect()
      unsub()
      reducedMq.removeEventListener('change', onMotion)
      document.removeEventListener('visibilitychange', onVis)
      cv.removeEventListener('pointerdown', onDown)
      cv.removeEventListener('pointermove', onMove)
      cv.removeEventListener('pointerup', onUp)
      cv.removeEventListener('pointercancel', onUp)
      cv.removeEventListener('pointerleave', onLeave)
    }
  }, [hub, places])

  return (
    <>
      {/* Decorative: the figure's caption is the text alternative. */}
      <canvas ref={canvasRef} className={s.globeCanvas} aria-hidden="true" />
      <span ref={tipRef} className={tipClassName ?? s.gtip} hidden aria-hidden="true" />
    </>
  )
}
