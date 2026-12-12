// src/components/layout/Footer.tsx
import Link from 'next/link'
import { SITE_NAME, CONTACT_EMAIL } from '@/lib/site'
import { CookieSettingsButton } from '@/components/analytics/CookieSettingsButton'

export function Footer() {
  return (
    <footer className="border-t border-border bg-bg">
      <div className="mx-auto max-w-[1320px] px-4 py-10 sm:px-6">
        <div className="grid grid-cols-1 gap-8 md:grid-cols-4">
          <div className="col-span-1 md:col-span-2">
            <div className="flex items-center gap-2">
              <div className="flex size-7 items-center justify-center rounded-md bg-brand">
                <span className="text-xs font-bold text-fg-onbrand">M</span>
              </div>
              <span className="type-h3 text-fg-strong">{SITE_NAME}</span>
            </div>
            <p className="mt-3 max-w-md text-[0.8125rem] leading-relaxed text-fg-muted">
              A directory of medical conferences, courses and CPD opportunities, pulled daily from royal colleges,
              faculties, specialist societies and international congresses. We don&apos;t take bookings — every
              listing links through to the organiser&apos;s own registration page.
            </p>
            <div className="mt-5 inline-flex flex-col gap-1 rounded-lg border border-border bg-surface px-4 py-3">
              <span className="type-mono-label text-fg-subtle">Contact us</span>
              <a
                href={`mailto:${CONTACT_EMAIL}`}
                className="inline-flex min-h-11 items-center text-[0.8125rem] font-medium text-fg transition-colors duration-150 hover:text-brand-text lg:min-h-0"
              >
                {CONTACT_EMAIL}
              </a>
            </div>
          </div>

          <div>
            <h3 className="type-mono-label mb-3 text-fg-subtle">Platform</h3>
            <ul className="lg:space-y-2.5">
              <FooterLink href="/conferences">Directory</FooterLink>
              <FooterLink href="/societies">Societies</FooterLink>
              <FooterLink href="/submit">Submit an event</FooterLink>
              <FooterLink href="/saved">Saved events</FooterLink>
              <FooterLink href="/cpd" prefetch={false}>CPD log</FooterLink>
              <FooterLink href="/settings">Notifications</FooterLink>
            </ul>
          </div>

          <div>
            <h3 className="type-mono-label mb-3 text-fg-subtle">Legal</h3>
            <ul className="lg:space-y-2.5">
              <FooterLink href="/privacy">Privacy policy</FooterLink>
              <FooterLink href="/terms">Terms of service</FooterLink>
              <FooterLink href="/cookies">Cookie policy</FooterLink>
              <li>
                <CookieSettingsButton className="flex min-h-11 items-center text-[0.8125rem] text-fg-muted transition-colors duration-150 hover:text-fg lg:inline lg:min-h-0" />
              </li>
            </ul>
          </div>
        </div>

        <div className="mt-10 flex flex-col items-center justify-between gap-3 border-t border-border-subtle pt-6 sm:flex-row">
          <p className="text-[0.8125rem] text-fg-subtle">© {new Date().getFullYear()} {SITE_NAME}.</p>
          <p className="text-[0.8125rem] text-fg-subtle">Data refreshed daily · not affiliated with any listed society</p>
        </div>
      </div>
    </footer>
  )
}

function FooterLink({ href, children, prefetch }: { href: string; children: React.ReactNode; prefetch?: boolean }) {
  return (
    <li>
      <Link href={href} prefetch={prefetch} className="flex min-h-11 items-center text-[0.8125rem] text-fg-muted transition-colors duration-150 hover:text-fg lg:inline lg:min-h-0">
        {children}
      </Link>
    </li>
  )
}
