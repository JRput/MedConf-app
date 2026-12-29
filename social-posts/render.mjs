// Renders social posts in the website's look (Linen background, Barlow Condensed capitals, teal, ink closing slide).
//   npm install && node render.mjs posts.json outdir
// A post has either "rows" (hook, one list slide, closing slide) or "events" (the specialty carousel: study leave
// form, one card per conference, closing timeline). The carousel alternates light and black slides.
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
.fh{font-size:142px}.form{background:#FBF8F2;border:3px solid #121110;padding:36px 48px 34px;position:relative}
.o{display:flex;align-items:center;gap:30px;padding:24px 0;border-top:2px solid #E0D8C8}.box{width:50px;height:50px;border:4px solid #0c5e58;flex:none}
.o .od{font:700 60px/1 Barlow;color:#0c5e58;width:210px;flex:none;text-transform:uppercase}.o .on{font-size:35px;font-weight:600;line-height:1.2}.o .on span{display:block;font-weight:400;font-size:29px;color:#5f5a50;margin-top:4px}
.ap{border-top:2px solid #E0D8C8;padding-top:26px;display:flex;gap:26px;align-items:baseline}.ap div{font:700 46px/1 Barlow;color:#0c5e58}
.art{position:absolute;right:64px;top:128px;width:310px;height:310px;opacity:var(--art);color:var(--teal)}
.ev{--bg:#F6F1E7;--teal:#0c5e58;--line:#E0D8C8;--mute:#5f5a50;--art:.5}.ev.ink{--bg:#121110;--teal:#67bdb2;--line:#33302b;--mute:#a8a294;--art:.6}
.ev>*{position:relative}.ev>.art{position:absolute}.tick{display:flex;gap:20px;align-items:center}.tick svg{width:44px;height:44px;color:var(--teal)}
.dt{font:700 200px/.88 Barlow;text-transform:uppercase;letter-spacing:-3px;color:var(--teal);margin-top:50px}.en{font:700 82px/1 Barlow;margin-top:26px}
.go{border-left:8px solid var(--teal);padding-left:32px;font-size:41px;line-height:1.36;font-weight:600}
.pt{font-size:34px;line-height:1.3;padding:9px 0 9px 46px;position:relative}.pt::before{content:'';position:absolute;left:4px;top:25px;width:16px;height:16px;background:var(--teal)}
.st{display:flex;border-top:2px solid var(--line);padding-top:26px}.st>div{flex:1;padding-right:20px}.st .m{font-size:22px;color:var(--mute)}.st strong{display:block;font:700 56px/1.05 Barlow;margin-top:8px}.st em{display:block;font-style:normal;font-size:25px;color:var(--mute);margin-top:4px}
.bar{background:#0F766E;color:#fff;font-size:36px;font-weight:600;padding:26px 32px;margin-top:32px}
.tl{position:relative;margin-left:14px;border-left:4px solid #0c5e58}.tl>div{position:relative;padding:0 0 19px 46px}.tl>div:last-child{padding-bottom:0}.tl>div::before{content:'';position:absolute;left:-15px;top:5px;width:18px;height:18px;border-radius:50%;background:#F6F1E7;border:4px solid #0c5e58}
.tl .m{font-size:23px;color:#0c5e58}.tl p{font-size:34px;line-height:1.25;color:#121110;font-weight:600;margin-top:4px}
.ink{background:#121110;color:#efece5}.ink p,.ink .m{color:#a8a294}.ink b{color:#67bdb2}
.btn{background:#0F766E;color:#fff;border-radius:99px;font-size:46px;font-weight:600;padding:32px 56px;align-self:flex-start}
.g{position:absolute;right:-330px;top:120px;width:900px;opacity:.45}`

const globe = `<svg class="g" viewBox="0 0 400 400" fill="none" stroke="#a8d3cd" stroke-width="1.2"><circle cx="200" cy="200" r="198"/><ellipse cx="200" cy="200" rx="130" ry="198"/><ellipse cx="200" cy="200" rx="55" ry="198"/><path d="M2 200H398M30 100Q200 140 370 100M30 300Q200 260 370 300"/></svg>`

const listSlide = (p) =>
  `<div class="s"><div class="top"><h2>${rich(p.listTitle)}</h2></div><div class="sp"></div>${p.rows
    .map((r) => `<div class="r"><div class="d">${esc(r.day)}${r.month ? `<small>${esc(r.month)}</small>` : ''}</div><div><div class="n">${esc(r.name)}</div><div class="w">${esc(r.detail)}</div></div></div>`)
    .join('')}<div class="sp"></div><span class="m" style="font-size:23px">${esc(p.foot)}</span></div>`

// Topic drawings for conference cards. A tube is a thick line with a thinner background-coloured line on top.
const tube = (d, w) =>
  `<path d="${d}" stroke="currentColor" stroke-width="${w}"/><path d="${d}" stroke="var(--bg)" stroke-width="${w - 7}"/>`
const ART = {
  gut: tube('M105 330V120Q105 70 155 70H345Q395 70 395 120V300Q395 350 345 350H300Q270 350 270 385V440', 58) +
    tube('M185 150H300Q325 150 325 172T300 194H200Q175 194 175 216T200 238H300Q325 238 325 260T300 282H190', 30),
  iron: [0, 60, 120].map((r) => `<ellipse cx="250" cy="250" rx="215" ry="82" transform="rotate(${r} 250 250)" stroke="currentColor" stroke-width="4"/>`).join('') +
    '<circle cx="250" cy="250" r="58" fill="var(--bg)" stroke="currentColor" stroke-width="4"/><text x="250" y="273" text-anchor="middle" font-family="Barlow" font-weight="700" font-size="68" fill="currentColor">Fe</text>' +
    [[465, 250], [142, 436], [142, 64]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="13" fill="currentColor"/>`).join(''),
  bileduct: tube('M150 60L250 150M350 60L250 150M250 150V440M250 235Q205 235 185 262', 34) +
    '<path d="M196 250C150 235 92 275 82 335C74 388 122 410 158 378C196 345 214 290 196 250Z" fill="var(--bg)" stroke="currentColor" stroke-width="4"/>' +
    [[118, 352, 13], [146, 336, 10], [250, 330, 11], [250, 385, 9]].map(([x, y, r]) => `<circle cx="${x}" cy="${y}" r="${r}" fill="currentColor"/>`).join(''),
}
const tick = '<svg viewBox="0 0 44 44" fill="none" stroke="currentColor" stroke-width="4"><path d="M3 3H41V41H3Z"/><path d="M11 23L19 31L34 13"/></svg>'

const formSlide = (p) =>
  `<div class="s"><div class="top"><img src="${logo}"><span class="m">${esc(p.tag)}</span></div><div class="sp"></div><h1 class="fh" data-fit>${rich(p.hook)}</h1><p style="margin:26px 0 40px">${esc(p.sub)}</p><div class="form"><div class="m" style="margin-bottom:26px">Reason for leave: choose 1 of ${p.events.length}</div>${p.events
    .map((e) => `<div class="o"><div class="box"></div><div class="od">${esc(e.date)}</div><div class="on">${esc(e.short)}<span>${esc(e.city)}</span></div></div>`)
    .join('')}<div class="ap"><span class="m">Approved by:</span><div>${esc(p.approvedBy)}</div></div></div><div class="sp"></div><span class="m">Swipe to compare →</span></div>`

const eventSlide = (p, e, i) =>
  `<div class="s ev${i % 2 ? '' : ' ink'}"><svg class="art" viewBox="0 0 500 500" fill="none" stroke-linecap="round" stroke-linejoin="round">${ART[e.art] ?? ''}</svg><div class="top"><span class="m tick">${tick}Option ${i + 1} of ${p.events.length}</span><span class="m">${esc(e.organiser)}</span></div><div class="dt">${esc(e.date)}</div><div class="en">${esc(e.name)}</div><div class="sp"></div><div class="go">${esc(e.goIf)}</div><div class="half"></div><div>${e.points
    .map((t) => `<div class="pt">${esc(t)}</div>`)
    .join('')}</div><div class="sp"></div><div class="st">${e.strip
    .map(([label, big, small]) => `<div><span class="m">${esc(label)}</span><strong>${esc(big)}</strong><em>${esc(small)}</em></div>`)
    .join('')}</div>${e.bar ? `<div class="bar">${esc(e.bar)}</div>` : ''}<span class="m" style="font-size:21px;margin-top:30px">${esc(p.foot)}</span></div>`

const timelineSlide = (p) =>
  `<div class="s"><div class="top"><img src="${logo}"><span class="m" style="text-transform:none;letter-spacing:0;color:#0c5e58;font-size:30px">medi-con.co.uk</span></div><div class="sp"></div><h1 style="font-size:132px">${rich(p.ctaHook)}</h1><p style="margin:24px 0 34px;font-size:35px">${esc(p.ctaSub)}</p><div class="tl">${p.timeline
    .map(([when, what]) => `<div><span class="m">${esc(when)}</span><p>${esc(what)}</p></div>`)
    .join('')}</div><div class="sp"></div><div class="btn" style="align-self:stretch;text-align:center;padding:28px">${esc(p.button)}</div><p style="font-size:31px;text-align:center;margin-top:24px">${esc(p.closing)}</p></div>`

const listPost = (p) => [
  `<div class="s">${globe}<div class="top"><img src="${logo}"><span class="m">${esc(p.tag)}</span></div><div class="sp"></div><h1 data-fit>${rich(p.hook)}</h1><p style="margin-top:44px">${esc(p.sub)}</p><div class="half"></div><span class="m">Swipe →</span></div>`,
  listSlide(p),
  `<div class="s ink"><div class="top"><span class="m">MediCon</span><span class="m">Free</span></div><div class="sp"></div><h1 data-fit>${rich(p.ctaHook)}</h1><p style="margin:44px 0 60px">${esc(p.ctaSub)}</p><div class="btn">medi-con.co.uk →</div><div class="half"></div><span class="m">${esc(p.closing)}</span></div>`,
]

const slides = (p) => (p.events ? [formSlide(p), ...p.events.map((e, i) => eventSlide(p, e, i)), timelineSlide(p)] : listPost(p))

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
      let size = h ? parseInt(getComputedStyle(h).fontSize) : 0
      while (h && over(s) && size > 104) h.style.fontSize = `${(size -= 6)}px`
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
