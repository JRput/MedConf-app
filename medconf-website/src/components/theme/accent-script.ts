// Server-safe (no 'use client'): the root layout (a server component) inlines this no-flash script. Kept out of the
// 'use client' AccentProvider so the server never imports a value from a client module (guard:
// src/lib/__tests__/server-client-boundary.test.ts).
export const ACCENT_STORAGE_KEY = 'medconf-accent'

export const accentNoFlashScript = `(function(){try{var a=localStorage.getItem('${ACCENT_STORAGE_KEY}');document.documentElement.dataset.accent=(a==='ink'||a==='teal')?a:'teal';}catch(e){document.documentElement.dataset.accent='teal';}})();`
