import { ImageResponse } from 'next/og'
import { readFile } from 'node:fs/promises'
import path from 'node:path'

// iOS home-screen icon: same MC tile, full-bleed (iOS applies its own rounded mask).
export const size = { width: 180, height: 180 }
export const contentType = 'image/png'

export default async function AppleIcon() {
  // Bold weight comes from a real font file already in the repo (NotoSans-Bold), so 700 is honoured.
  const bold = await readFile(path.join(process.cwd(), 'public', 'fonts', 'NotoSans-Bold.ttf'))
  return new ImageResponse(
    (
      <div
        style={{
          width: '100%',
          height: '100%',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          background: '#0f766e',
          color: '#ffffff',
          fontFamily: 'Noto Sans',
          fontSize: 84,
          fontWeight: 700,
          letterSpacing: 2,
        }}
      >
        MC
      </div>
    ),
    { ...size, fonts: [{ name: 'Noto Sans', data: bold, weight: 700, style: 'normal' }] }
  )
}
