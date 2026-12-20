import { ImageResponse } from 'next/og'

// iOS home-screen icon: same MC tile, full-bleed (iOS applies its own rounded mask).
export const size = { width: 180, height: 180 }
export const contentType = 'image/png'

export default function AppleIcon() {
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
          fontSize: 84,
          fontWeight: 700,
          letterSpacing: 2,
        }}
      >
        MC
      </div>
    ),
    { ...size }
  )
}
