// Renders social posts in the website's look (Linen background, Barlow Condensed capitals, teal, ink closing slide).
//   npm install && node render.mjs posts.json outdir
// A post has either "rows" (one list slide) or "events" (one detailed card each, for three conferences).
// Per post: slide-1.jpg … (1080x1350, Instagram), linkedin.pdf (one page per slide) and sheet.jpg (all slides, for review).
// Colours are the tokens in medconf-website/src/app/globals.css. If the site's look changes, change them here too.
import { createRequire } from 'node:module'
import { execSync } from 'node:child_process'
import { mkdirSync, readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const require = createRequire(import.meta.url)
let playwright
try { playwright = require('playwright') } catch { playwright = require(path.join(execSync('npm root -g').toString().trim(), 'playwright')) }

const HERE = path.dirname(fileURLToPath(import.meta.url))
const [, , input = 'posts.json', outDir = 'out'] = process.argv
const W = 1080, H = 1350

const file = (p, type) => `data:${type};base64,${readFileSync(p).toString('base64')}`
const font = (family, name, weight) =>
  `@font-face{font-family:${family};font-weight:${weight};src:url(${file(path.join(HERE, `node_modules/@fontsource/${name}/files/${name}-latin-${weight}-normal.woff2`), 'font/woff2')})}`
const logo = file(path.join(HERE, '../medconf-website/public/brand/medicon-logo-light.svg'), 'image/svg+xml')

const esc = (s = '') => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
// **words** = teal accent
const rich = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>')

const css = `
${font('Barlow', 'barlow-condensed', 700)}${font('Inter', 'inter', 400)}${font('Inter', 'inter', 600)}${font('Mono', 'jetbrains-mono', 400)}
@page{size:${W}px ${H}px;margin:0}*{box-sizing:border-box;margin:0}body{width:${W}px;-webkit-print-color-adjust:exact}
.s{width:${W}px;height:${H}px;background:#F6F1E7;color:#121110;padding:84px;display:flex;flex-direction:column;font-family:Inter;position:relative;overflow:hidden;break-after:page}
.s:last-child{break-after:auto}
.top{display:flex;justify-content:space-between;align-items:flex-start;gap:40px;position:relative}.top img{height:72px}
.m{font:400 26px Mono;letter-spacing:2px;text-transform:uppercase;color:#5f5a50;position:relative}
h1{font:700 184px/.92 Barlow;text-transform:uppercase;letter-spacing:-2px;position:relative}
h2{font:700 100px/.95 Barlow;text-transform:uppercase;letter-spacing:-1px}
b{color:#0c5e58;font-weight:inherit}p{font-size:40px;line-height:1.4;color:#46423a;position:relative}
.sp{flex:1}.half{flex:.4}
.r{display:flex;gap:38px;padding:27px 0;border-top:2px solid #E0D8C8;align-items:center}
.d{font:700 84px/.85 Barlow;width:116px;flex:none;text-align:center;color:#0c5e58}.d small{display:block;font:400 25px Mono;color:#5f5a50;margin-top:14px;letter-spacing:2px;text-transform:uppercase}
.n{font-size:37px;font-weight:600;line-height:1.2}.w{font-size:30px;line-height:1.35;color:#5f5a50;margin-top:8px}
.dt{font:700 190px/.9 Barlow;text-transform:uppercase;letter-spacing:-2px;color:#0c5e58}.en{font:700 82px/1 Barlow;margin-top:28px}
.f{display:flex;gap:30px;padding:24px 0;border-top:2px solid #E0D8C8;align-items:baseline}.f .m{width:190px;flex:none;font-size:23px}.f div{font-size:34px;line-height:1.35;color:#121110}
.ink{background:#121110;color:#efece5}.ink p,.ink .m{color:#a8a294}.ink b{color:#67bdb2}
.btn{background:#0F766E;color:#fff;border-radius:99px;font-size:46px;font-weight:600;padding:32px 56px;align-self:flex-start}
.g{position:absolute;right:-330px;top:120px;width:900px;opacity:.45}`

const globe = `<svg class="g" viewBox="0 0 400 400" fill="none" stroke="#a8d3cd" stroke-width="1.2"><circle cx="200" cy="200" r="198"/><ellipse cx="200" cy="200" rx="130" ry="198"/><ellipse cx="200" cy="200" rx="55" ry="198"/><path d="M2 200H398M30 100Q200 140 370 100M30 300Q200 260 370 300"/></svg>`

const listSlide = (p) =>
  `<div class="s"><div class="top"><h2>${rich(p.listTitle)}</h2></div><div class="sp"></div>${p.rows
    .map((r) => `<div class="r"><div class="d">${esc(r.day)}${r.month ? `<small>${esc(r.month)}</small>` : ''}</div><div><div class="n">${esc(r.name)}</div><div class="w">${esc(r.detail)}</div></div></div>`)
    .join('')}<div class="sp"></div><span class="m" style="font-size:23px">${esc(p.foot)}</span></div>`

const eventCard = (p, e, i) =>
  `<div class="s"><div class="top"><span class="m">${esc(e.organiser)}</span><span class="m">${i + 1} of ${p.events.length}</span></div><div class="dt" style="margin-top:80px">${esc(e.date)}</div><div class="en">${esc(e.name)}</div><div class="half"></div>${e.facts
    .map(([label, text]) => `<div class="f"><span class="m">${esc(label)}</span><div>${esc(text)}</div></div>`)
    .join('')}<div class="sp"></div><span class="m" style="font-size:23px">${esc(p.foot)}</span></div>`

const slides = (p) => [
  `<div class="s">${globe}<div class="top"><img src="${logo}"><span class="m">${esc(p.tag)}</span></div><div class="sp"></div><h1 data-fit>${rich(p.hook)}</h1><p style="margin-top:44px">${esc(p.sub)}</p><div class="half"></div><span class="m">Swipe →</span></div>`,
  ...(p.events ? p.events.map((e, i) => eventCard(p, e, i)) : [listSlide(p)]),
  `<div class="s ink"><div class="top"><span class="m">MediCon</span><span class="m">Free</span></div><div class="sp"></div><h1 data-fit>${rich(p.ctaHook)}</h1><p style="margin:44px 0 60px">${esc(p.ctaSub)}</p><div class="btn">medi-con.co.uk →</div><div class="half"></div><span class="m">${esc(p.closing)}</span></div>`,
]

const posts = JSON.parse(readFileSync(input, 'utf8')).posts
const browser = await playwright.chromium.launch()
let failed = false
await Promise.all(posts.map(async (post) => {
  const dir = path.join(outDir, post.id)
  mkdirSync(dir, { recursive: true })
  const page = await browser.newPage({ viewport: { width: W, height: H } })
  await page.setContent(`<style>${css}</style>${slides(post).join('')}`)
  await page.evaluate(() => document.fonts.ready)
  // Shrink a long hook until it fits its slide; report anything that still overflows.
  const bad = await page.evaluate(() => {
    const over = (s) => s.scrollHeight > s.clientHeight || s.scrollWidth > s.clientWidth
    const issues = []
    document.querySelectorAll('.s').forEach((s, i) => {
      s.querySelectorAll('.g').forEach((g) => (g.style.display = 'none'))
      const h = s.querySelector('[data-fit]')
      let size = 184
      while (h && over(s) && size > 110) h.style.fontSize = `${(size -= 6)}px`
      if (over(s)) issues.push(i + 1)
      s.querySelectorAll('.g').forEach((g) => (g.style.display = ''))
    })
    return issues
  })
  if (bad.length) { failed = true; console.error(`${post.id}: text does not fit on slide ${bad.join(', ')}`) }
  const parts = await page.$$('.s')
  for (const [i, el] of parts.entries()) await el.screenshot({ path: path.join(dir, `slide-${i + 1}.jpg`), type: 'jpeg', quality: 92 })
  await page.pdf({ path: path.join(dir, 'linkedin.pdf'), width: `${W}px`, height: `${H}px`, printBackground: true })
  await page.addStyleTag({ content: 'body{width:auto;display:flex;gap:40px;padding:40px;background:#d9d3c6}.s{flex:none}' })
  await page.setViewportSize({ width: parts.length * (W + 40) + 40, height: H + 80 })
  await page.screenshot({ path: path.join(dir, 'sheet.jpg'), type: 'jpeg', quality: 85 })
}))
await browser.close()
console.log(`${posts.length} posts rendered to ${outDir}`)
if (failed) process.exit(1)
