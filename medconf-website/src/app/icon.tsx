import { ImageResponse } from 'next/og'

// Favicon: the MC tile (brand teal #0f766e, white bold "MC"). Next serves this at /icon and adds
// the <link rel="icon">. The system bold sans is used because ImageResponse cannot read the
// next/font Figtree files; it is only 32px. src/app/favicon.ico was removed so this is the
// only icon browsers can pick.
export const size = { width: 32, height: 32 }
export const contentType = 'image/png'

export default function Icon() {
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
          fontSize: 15,
          fontWeight: 700,
          letterSpacing: 0.3,
        }}
      >
        MC
      </div>
    ),
    { ...size }
  )
}
