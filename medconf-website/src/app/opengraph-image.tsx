import { ImageResponse } from 'next/og'
import { readFile } from 'node:fs/promises'
import path from 'node:path'
import { SITE_NAME } from '@/lib/site'
import { SHARE_IMAGE_ALT } from './share-image'

// Share image for links (Open Graph and Twitter): Linen background, the MC tile, the tagline set as a poster and a
// small line with the site name (SITE_NAME, so a rename is one edit in lib/site.ts). No event data and no user data.
// next/og has no CSS variables, so the values below are the Linen / ink / brand tokens from globals.css as literals. The font is Noto Sans Bold from public/fonts (the one
// the favicon already uses), NOT Barlow Condensed: ImageResponse cannot load the next/font files.
export const alt = SHARE_IMAGE_ALT
export const size = { width: 1200, height: 630 }
export const contentType = 'image/png'

const LINEN = '#F6F1E7'
const INK = '#121110'
const MUTED = '#5f5a50'
const BRAND = '#0f766e'

export default async function OpengraphImage() {
  const bold = await readFile(path.join(process.cwd(), 'public', 'fonts', 'NotoSans-Bold.ttf'))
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
        <div
          style={{
            width: 96,
            height: 96,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            background: BRAND,
            borderRadius: 20,
            color: '#ffffff',
            fontSize: 46,
            fontWeight: 700,
            letterSpacing: 1,
          }}
        >
          MC
        </div>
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
        <div
          style={{
            display: 'flex',
            color: MUTED,
            fontSize: 26,
            fontWeight: 700,
            letterSpacing: 5,
            textTransform: 'uppercase',
          }}
        >
          {SITE_NAME}
        </div>
      </div>
    ),
    { ...size, fonts: [{ name: 'Noto Sans', data: bold, weight: 700, style: 'normal' }] }
  )
}
