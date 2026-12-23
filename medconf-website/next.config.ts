import type { NextConfig } from "next";

// No full CSP on purpose: the root layout has an inline theme script.
const securityHeaders = [
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Content-Security-Policy", value: "frame-ancestors 'none'" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(self)" },
];

const nextConfig: NextConfig = {
  // LinkedIn sign-in is live since 2026-12-22 (lib/auth/oauth.ts). To hide the button, set the variable to "off" in Vercel
  // and push a new build.
  env: {
    NEXT_PUBLIC_AUTH_LINKEDIN: process.env.NEXT_PUBLIC_AUTH_LINKEDIN ?? "on",
  },
  async headers() {
    return [{ source: "/(.*)", headers: securityHeaders }];
  },
};

export default nextConfig;
