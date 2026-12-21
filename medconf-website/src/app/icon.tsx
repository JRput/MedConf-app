import { ImageResponse } from 'next/og'
import { readFile } from 'node:fs/promises'
import path from 'node:path'

// Favicon: the MC tile (brand teal #0f766e, white bold "MC"). Next serves this at /icon and adds
// the <link rel="icon">. The system bold sans is used because ImageResponse cannot read the
// next/font Barlow Condensed files; it is only 32px. src/app/favicon.ico was removed so this is the
// only icon browsers can pick.
export const size = { width: 32, height: 32 }
export const contentType = 'image/png'

export default async function Icon() {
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
          borderRadius: 7,
          color: '#ffffff',
          fontFamily: 'Noto Sans',
          fontSize: 15,
          fontWeight: 700,
          letterSpacing: 0.3,
        }}
      >
        MC
      </div>
    ),
    { ...size, fonts: [{ name: 'Noto Sans', data: bold, weight: 700, style: 'normal' }] }
  )
}
