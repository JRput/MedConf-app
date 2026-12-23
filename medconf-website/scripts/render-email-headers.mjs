// Draws public/brand/email/<name>-header.png: the logo and headline at the top of every email we send, as one picture
// because Gmail and Outlook show neither SVG nor our headline font. Re-run after a logo, colour or wording change:
//   node scripts/render-email-headers.mjs <path to Barlow Condensed 700 .woff2>   (needs Playwright)
// The words are repeated as alt text in src/lib/email/welcome.ts and medconf-scraper/email_templates.py (HEADERS).
import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'

const { chromium } = createRequire(import.meta.url)('playwright')
const pub = fileURLToPath(new URL('../public/', import.meta.url))
const data = (file, type) => `data:${type};base64,${readFileSync(file).toString('base64')}`
const logoSource = readFileSync(new URL('../src/components/brand/Logo.tsx', import.meta.url), 'utf8')
const mark = [...logoSource.matchAll(/ d="([^"]+)"/g)].map((m) => `<path fill="#0f766e" d="${m[1]}"/>`).join('')

const HEADLINES = {
  welcome: 'Welcome.<br><b>Glad you’re</b> here.',
  abstract: 'Abstracts<br><b>close</b> soon.',
  'early-bird': 'Early bird<br><b>ends</b> soon.',
  start: 'Nearly<br><b>time</b> to go.',
  reminder: 'Don’t miss<br><b>this one.</b>',
  digest: 'Your week<br><b>at a glance.</b>',
  confirm: 'Just one<br><b>more</b> click.',
  recovery: 'Let’s get you<br><b>back in.</b>',
  'sign-in': 'Your link<br><b>to sign in.</b>',
  'email-change': 'New email?<br><b>Let’s confirm</b> it.',
  invite: 'You’re<br><b>invited.</b>',
  code: 'Your<br><b>security</b> code.',
}

// A light globe outline at the right edge, echoing the homepage.
const cx = 520, cy = 215, r = 190
const globe = [
  `<circle cx="${cx}" cy="${cy}" r="${r}"/>`,
  ...[0.3, 0.65].map((k) => `<ellipse cx="${cx}" cy="${cy}" rx="${r * k}" ry="${r}"/>`),
  ...[-0.6, -0.2, 0.2, 0.6].map((k) => `<ellipse cx="${cx}" cy="${cy + r * k}" rx="${r * Math.sqrt(1 - k * k)}" ry="${14}"/>`),
].join('')

const html = (headline) => `<style>
@font-face{font-family:B;font-weight:700;src:url(${data(process.argv[2], 'font/woff2')})}
body{margin:0;width:600px;height:300px;background:#F6F1E7;position:relative;overflow:hidden}
svg.g{position:absolute;inset:0}
.logo{position:absolute;left:32px;top:32px;height:42px;display:flex;gap:9.5px}
.logo i{width:109.84px;height:42px;background:#121110;-webkit-mask:url(${data(pub + 'brand/medicon-wordmark.svg', 'image/svg+xml')}) 0 0/100% 100% no-repeat}
h1{position:absolute;left:32px;bottom:26px;margin:0;font:700 74px/.92 B;letter-spacing:-.01em;text-transform:uppercase;color:#121110}
b{color:#0c5e58}</style>
<svg class="g" width="600" height="300" fill="none" stroke="#a8d3cd" stroke-width="1">${globe}</svg>
<div class="logo"><svg width="33.77" height="42" viewBox="0 0 498.546 620">${mark}</svg><i></i></div>
<h1>${headline}</h1>`

const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: 600, height: 300 }, deviceScaleFactor: 2 })
for (const [name, headline] of Object.entries(HEADLINES)) {
  await page.setContent(html(headline))
  await page.evaluate(() => document.fonts.ready)
  await page.screenshot({ path: `${pub}brand/email/${name}-header.png` })
}
await browser.close()
