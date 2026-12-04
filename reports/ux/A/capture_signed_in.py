#!/usr/bin/env python3
"""Capture the signed-in screens Brief A changed (mobile 390x844 + desktop 1366x900, light + dark).

Credentials are never read, stored or printed. You sign in yourself in a headed browser; only the
browser's storage state (cookies) is saved, to a path you choose OUTSIDE the repo. Delete it afterwards.

  # 1. one-off: sign in by hand, the script waits for /dashboard then saves the session
  medconf-scraper/.venv/bin/python reports/ux/A/capture_signed_in.py --save-state ~/medconf-state.json

  # 2. capture (site must be running: cd medconf-website && npm run build && PORT=3002 npm run start)
  medconf-scraper/.venv/bin/python reports/ux/A/capture_signed_in.py ~/medconf-state.json [--base http://localhost:3002]
"""
import argparse, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
VPS = {"mobile": (390, 844), "desktop": (1366, 900)}

def save_state(base, out):
    with sync_playwright() as p:
        b = p.chromium.launch(headless=False)
        ctx = b.new_context()
        pg = ctx.new_page()
        pg.goto(f"{base}/auth/login")
        print("Sign in in the browser window. Waiting up to 5 minutes for /dashboard ...")
        pg.wait_for_url("**/dashboard*", timeout=300_000)
        ctx.storage_state(path=out)
        Path(out).chmod(0o600)
        print(f"Saved session state to {out} (cookies only; delete it when done).")
        b.close()

def shot(pg, vp, name, theme):
    pg.wait_for_timeout(1200)
    pg.screenshot(path=str(ROOT / vp / f"{name}-{theme}.png"), full_page=True)
    w = pg.evaluate("document.scrollingElement.scrollWidth")
    flag = "  <-- HORIZONTAL SCROLL" if vp == "mobile" and w > 390 else ""
    print(f"{vp:7} {theme:5} {name:34} scrollWidth={w}{flag}")

def try_click(pg, selector_text):
    try:
        pg.get_by_role("button", name=selector_text).first.click(timeout=3000)
        pg.wait_for_timeout(500)
        return True
    except Exception:
        return False

def capture(base, state):
    for vp in VPS:
        (ROOT / vp).mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        for vp, (w, h) in VPS.items():
            for theme in ("light", "dark"):
                ctx = b.new_context(viewport={"width": w, "height": h}, color_scheme=theme, storage_state=state)
                ctx.add_init_script(f"try{{localStorage.setItem('medconf-theme','{theme}')}}catch(e){{}}")
                pg = ctx.new_page()
                go = lambda path: pg.goto(base + path, wait_until="load")

                # directory: filters closed, then open (mobile sheet) / always visible (desktop)
                go("/conferences"); shot(pg, vp, "directory-filters-closed", theme)
                if vp == "mobile":
                    try_click(pg, "Filters"); shot(pg, vp, "directory-filters-open", theme)
                    pg.keyboard.press("Escape")
                go("/conferences?scope=uk");            shot(pg, vp, "directory-location-uk", theme)
                go("/conferences?scope=international"); shot(pg, vp, "directory-location-international", theme)
                go("/conferences?scope=online");        shot(pg, vp, "directory-location-online", theme)
                go("/conferences?nonclinical=1");       shot(pg, vp, "directory-nonclinical-on", theme)
                go("/conferences?q=ESMO&sort=relevance"); shot(pg, vp, "directory-search-relevance", theme)
                go("/conferences?sort=deadline");       shot(pg, vp, "directory-deadline-soonest", theme)
                go("/conferences?price=under-100");     shot(pg, vp, "directory-price-band", theme)
                # sort menu open
                go("/conferences")
                if try_click(pg, "Sort"): shot(pg, vp, "directory-sort-menu-open", theme)
                # one full event page (first result link)
                go("/conferences")
                href = pg.evaluate("(document.querySelector('a[href^=\"/conferences/\"]')||{}).getAttribute?.('href')")
                if href: go(href); shot(pg, vp, "event-full", theme)
                for name, path in [("saved", "/saved"), ("calendar", "/calendar"), ("dashboard", "/dashboard"),
                                   ("notifications", "/dashboard/notifications"), ("settings", "/settings"),
                                   ("onboarding", "/onboarding")]:
                    go(path); shot(pg, vp, name, theme)
                # notification bell popover
                go("/dashboard")
                try:
                    pg.get_by_role("button", name="Notifications").first.click(timeout=3000)
                    shot(pg, vp, "notification-bell-open", theme)
                except Exception:
                    print(f"{vp} {theme}: bell not found")
                ctx.close()
        b.close()

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("state", nargs="?", help="storage-state JSON from --save-state")
    ap.add_argument("--save-state", metavar="PATH")
    ap.add_argument("--base", default="http://localhost:3002")
    a = ap.parse_args()
    if a.save_state: save_state(a.base, a.save_state)
    elif a.state: capture(a.base, a.state)
    else: ap.error("give a state file, or --save-state PATH")
