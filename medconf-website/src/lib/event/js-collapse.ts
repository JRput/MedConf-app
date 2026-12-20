// src/lib/event/js-collapse.ts
// ONE switch for the event page's script-dependent states (the collapsed long fee list and the key-dates line that draws
// once). `layout.tsx` adds `js-collapse` to <html> from an inline script in <head>, which runs before the first paint, so
// the stylesheet can key on `html.js-collapse` (works in every browser that runs scripts — no dependence on the newer
// `scripting` media feature) and so the component knows the collapsed state really is in effect. Without scripts the
// class is never added: every row is open, the toggle is hidden, the line is drawn.
export const JS_COLLAPSE_CLASS = 'js-collapse'

/** Source of the inline script (kept here so the class name lives in one place). Server-safe: no React import. */
export const JS_COLLAPSE_SCRIPT = `document.documentElement.classList.add('${JS_COLLAPSE_CLASS}')`
