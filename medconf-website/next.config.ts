import type { NextConfig } from "next";

// No full CSP on purpose: the root layout has an inline theme script.
const securityHeaders = [
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Content-Security-Policy", value: "frame-ancestors 'none'" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
];

// Location is allowed (for this site only) on the Atlas, whose Near me asks for it after a tap, and on the directory
// list at exactly /conferences, whose "Nearest" sort asks for it the same way (ATLAS-P2-T2); every other page keeps it
// off (event pages under /conferences/ included). The rules never overlap on one path: the default's pattern leaves out
// /atlas (and anything under it) and the bare /conferences path, and each of those has its own rule.
const permissions = (geolocation: "()" | "(self)") => ({
  key: "Permissions-Policy",
  value: `camera=(), microphone=(), geolocation=${geolocation}`,
});

const nextConfig: NextConfig = {
  // LinkedIn sign-in is live since 2026-12-22 (lib/auth/oauth.ts). To hide the button, set the variable to "off" in Vercel
  // and push a new build.
  env: {
    NEXT_PUBLIC_AUTH_LINKEDIN: process.env.NEXT_PUBLIC_AUTH_LINKEDIN ?? "on",
    // Reminder and digest emails are live since 2026-12-23 (lib/email/status.ts): everyone can switch them on in Settings.
    // To lock the switches again, set the variable to "coming_soon" in Vercel and push a new build.
    NEXT_PUBLIC_EMAIL_STATUS: process.env.NEXT_PUBLIC_EMAIL_STATUS ?? "live",
  },
  // maplibre-gl (the Atlas map engine) would otherwise copy its whole dist folder (~5 MB) into the build: see
  // src/components/atlas/maplibre-build-loader.cjs. Only the minified worker is emitted.
  turbopack: {
    rules: {
      "maplibre-gl.mjs": { loaders: ["./src/components/atlas/maplibre-build-loader.cjs"] },
    },
  },
  async headers() {
    return [
      { source: "/((?!atlas(?:/|$))(?!conferences/?$).*)", headers: [...securityHeaders, permissions("()")] },
      { source: "/atlas/:path*", headers: [...securityHeaders, permissions("(self)")] },
      { source: "/conferences", headers: [...securityHeaders, permissions("(self)")] },
    ];
  },
};

export default nextConfig;
