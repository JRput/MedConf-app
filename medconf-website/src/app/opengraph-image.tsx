import { ImageResponse } from 'next/og'
import { readFile } from 'node:fs/promises'
import path from 'node:path'
import { SITE_NAME } from '@/lib/site'
import { SHARE_IMAGE_ALT } from './share-image'

// Share image for links (Open Graph and Twitter): Linen background, the MediCon logo (the pack's light-background
// artwork, public/brand/medicon-logo-light.svg, which carries the name) and the tagline set as a poster. No event data
// and no user data.
// next/og has no CSS variables, so the values below are the Linen / ink / brand tokens from globals.css as literals. The font is Noto Sans Bold from public/fonts (the one
// the share images use), NOT Barlow Condensed: ImageResponse cannot load the next/font files.
export const alt = SHARE_IMAGE_ALT
export const size = { width: 1200, height: 630 }
export const contentType = 'image/png'

const LINEN = '#F6F1E7'
const INK = '#121110'
const LOGO_W = 2260
const LOGO_H = 620
const LOGO_SHOWN_H = 96

export default async function OpengraphImage() {
  const [bold, logo] = await Promise.all([
    readFile(path.join(process.cwd(), 'public', 'fonts', 'NotoSans-Bold.ttf')),
    readFile(path.join(process.cwd(), 'public', 'brand', 'medicon-logo-light.svg')),
  ])
  const logoSrc = `data:image/svg+xml;base64,${logo.toString('base64')}`
  return new ImageResponse(
    (
      <div
        style={{
          width: '100%',
          height: '100%',
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'space-between',
          background: LINEN,
          padding: '72px 80px',
          fontFamily: 'Noto Sans',
        }}
      >
        {/* eslint-disable-next-line @next/next/no-img-element -- next/og renders plain img only */}
        <img src={logoSrc} alt={SITE_NAME} width={Math.round((LOGO_W / LOGO_H) * LOGO_SHOWN_H)} height={LOGO_SHOWN_H} />
        <div
          style={{
            display: 'flex',
            color: INK,
            fontSize: 104,
            fontWeight: 700,
            lineHeight: 0.98,
            letterSpacing: -3,
            textTransform: 'uppercase',
            maxWidth: 1000,
          }}
        >
          Every medical conference, just one click away.
        </div>
      </div>
    ),
    { ...size, fonts: [{ name: 'Noto Sans', data: bold, weight: 700, style: 'normal' }] }
  )
}
