import type { LegalDoc } from '@/lib/legal'

// Styles for the rendered Markdown. Scoped to .legal-prose; tokens come from globals.css, and so do the heading
// styles (poster page title, mono "Last updated" line, type-heading prose headings: `.legal-prose h1/h2/h3` in
// globals.css). Prose is held to 68ch so long-form reads comfortably; the page grid matches the other public pages.
const CSS = `
.legal-prose { color: var(--fg); font-size: 1rem; line-height: 1.65; max-width: 68ch; overflow-wrap: anywhere; }
.legal-prose p, .legal-prose ul, .legal-prose ol, .legal-prose blockquote { margin: 0.75rem 0; }
.legal-prose ul { list-style: disc; padding-left: 1.4rem; }
.legal-prose ol { list-style: decimal; padding-left: 1.4rem; }
.legal-prose li { margin: 0.3rem 0; }
.legal-prose a { color: var(--brand); text-decoration: underline; text-underline-offset: 2px; }
.legal-prose strong { color: var(--fg-strong); font-weight: 600; }
.legal-prose blockquote { border-left: 3px solid var(--border); padding-left: 1rem; color: var(--fg-muted); }
.legal-prose hr { border: 0; border-top: 1px solid var(--border); margin: 2rem 0; }
.legal-prose code { font-family: var(--font-mono); font-size: 0.85em; }
.legal-prose mark[data-placeholder] { background: var(--warn-subtle); color: var(--warn-text); box-shadow: inset 0 0 0 1px var(--warn-border); padding: 0 0.25em; border-radius: 3px; }
.legal-prose .legal-table { overflow-x: auto; margin: 1rem 0; -webkit-overflow-scrolling: touch; }
.legal-prose table { border-collapse: collapse; min-width: 32rem; width: 100%; font-size: 0.8125rem; }
.legal-prose th, .legal-prose td { border: 1px solid var(--border); padding: 0.5rem 0.65rem; text-align: left; vertical-align: top; }
.legal-prose th { background: var(--bg-subtle, transparent); color: var(--fg-strong); font-weight: 600; }
`

/** Shared shell for the three legal pages. */
export function LegalPage({ doc }: { doc: LegalDoc }) {
  return (
    <main className="mx-auto w-full max-w-[1180px] px-4 py-10 sm:px-6 sm:py-14">
      <style dangerouslySetInnerHTML={{ __html: CSS }} />
      <article className="legal-prose" dangerouslySetInnerHTML={{ __html: doc.html }} />
    </main>
  )
}
