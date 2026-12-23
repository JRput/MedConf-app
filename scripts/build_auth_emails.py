#!/usr/bin/env python3
"""Write the six Supabase account emails (supabase/templates/*.html and *.txt) in the shared email look.

  python3 scripts/build_auth_emails.py

The layout is `shell()` in medconf-scraper/email_templates.py, the same one the reminders and digest use; the words are
below. Edit here, re-run, then upload with scripts/supabase_auth_setup.py (EMAIL_TEMPLATES.md section 3c).
`{{ ... }}` are Supabase placeholders and are left as they are. test_auth_emails.py fails if the files are out of date.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "supabase", "templates")
sys.path.insert(0, os.path.join(ROOT, "medconf-scraper"))
import email_templates as et  # noqa: E402

NAME = et.SITE_NAME
HOUR = "This link works for 1 hour."
ONCE = "This link works once, for 1 hour."


def link(kind: str, extra: str = "") -> str:
    return "{{ .SiteURL }}/auth/callback?token_hash={{ .TokenHash }}&type=" + kind + extra


# file, subject, header, paragraphs, button (None = show the code), url, expiry, "wasn't you" line
EMAILS = [
    ("confirm_signup", f"Confirm your {NAME} account", "confirm",
     [f"Thank you for signing up to {NAME} with {{{{ .Email }}}}. Confirm it's your address and you're in.",
      "Next, we'll ask for your specialty and grade, so you see the most relevant events first."],
     "Confirm my email", link("signup"), HOUR,
     f"Didn't sign up to {NAME}? You can ignore this email and nothing will happen."),
    ("recovery", f"Reset your {NAME} password", "recovery",
     [f"Someone asked to reset the password for your {NAME} account, {{{{ .Email }}}}. If that was you, choose a new one here."],
     "Choose a new password", link("recovery", "&next=%2Fauth%2Freset-password"), ONCE,
     "Didn't ask for this? You can ignore this email. Your password stays the same."),
    ("magic_link", f"Your {NAME} sign-in link", "sign-in",
     [f"Here's your link to sign in to {NAME} as {{{{ .Email }}}}. You don't need a password."],
     "Sign in", link("magiclink"), ONCE,
     "Didn't ask to sign in? You can ignore this email, but please don't share the link with anyone."),
    ("email_change", f"Confirm your new email for {NAME}", "email-change",
     [f"You asked to change the email on your {NAME} account from {{{{ .Email }}}} to {{{{ .NewEmail }}}}. Confirm it here."],
     "Confirm the change", link("email_change"), HOUR,
     "Didn't ask for this? Ignore this email and consider changing your password. Your email stays as it is until the "
     "change is confirmed."),
    ("invite", f"You're invited to {NAME}", "invite",
     [f"You've been invited to join {NAME} with {{{{ .Email }}}}.",
      f"{NAME} brings medical conferences, courses and CPD from many organisers into one place, so you can find the "
      "right one without trawling through society websites. You book on the organiser's own site."],
     "Accept the invitation", link("invite"), HOUR,
     "Weren't expecting this? You can ignore this email."),
    ("reauthentication", f"Your {NAME} verification code", "code",
     [f"Enter this code in {NAME} to confirm it's you. We ask for it before a sensitive change to your account, "
      "{{ .Email }}."],
     None, None, "This code works for 1 hour. Please don't share it with anyone.",
     "Didn't ask for a code? Ignore this email and consider changing your password."),
]


def _muted(inner: str, margin: str) -> str:
    return f'<p class="mc-muted" style="margin:{margin};{et.FONT}font-size:14px;line-height:1.55;color:#5f5a50;">{inner}</p>'


def build() -> dict:
    """{file name: content}"""
    files = {}
    tagline = f"{NAME} \u00b7 medical conferences, courses and CPD in one place"
    for fname, subject, header, paras, label, url, expiry, not_you in EMAILS:
        content = [et.para("Hello,")] + [et.para(et._e(p)) for p in paras]
        text = ["Hello,"] + list(paras)
        if label:
            content += [
                et.button(url, label),
                _muted("If the button doesn't work, copy this link into your browser:", "0 0 4px"),
                f'<p class="mc-link" style="margin:0 0 20px;{et.FONT}font-size:13px;line-height:1.5;color:#0c5e58;'
                f'word-break:break-all;">{et._e(url)}</p>',
            ]
            text.append(f"{label}:\n{url}")
        else:
            content.append(
                '<table role="presentation" cellspacing="0" cellpadding="0" border="0" style="margin:10px 0 24px;"><tr>'
                '<td class="mc-body mc-rule" bgcolor="#F6F1E7" style="background-color:#F6F1E7;border:1px solid #E0D8C8;'
                f'border-radius:12px;padding:14px 24px;"><span class="mc-txt" style="{et.MONO}font-size:28px;font-weight:700;'
                'letter-spacing:6px;color:#1f1d19;">{{ .Token }}</span></td></tr></table>')
            text.append("Your code: {{ .Token }}")
        content += [_muted(et._e(expiry), "0 0 8px"), _muted(et._e(not_you), "0 0 24px"), et.sign_off("Thank you,")]
        text += [f"{expiry}\n{not_you}", f"Thank you,\nThe {NAME} team", f"--\n{tagline}\n{{{{ .SiteURL }}}}/privacy"]
        footer = f'{et._e(tagline)}<br>{et.small_link("{{ .SiteURL }}/privacy", "Privacy")}'
        files[fname + ".html"] = et.shell(subject, paras[0].split(". ")[0].rstrip(".") + "." if label else "Your code is inside.",
                                          header, "\n".join(content), footer, "{{ .SiteURL }}")
        files[fname + ".txt"] = "\n\n".join(text) + "\n"
    return files


if __name__ == "__main__":
    for name, body in build().items():
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as fh:
            fh.write(body)
        print("wrote supabase/templates/" + name)
