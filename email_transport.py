"""Shared Gmail-API / SMTP / Slack transport for advisor emails.

Primary path: Gmail API using the shared Google OAuth token (needs the gmail.send scope) —
works from cloud IPs (GitHub Actions). SMTP is a local-only fallback (Google blocks
app-password login from datacenter IPs). Slack is the last resort when email itself is down.

Shared by weekly_advisor.py, weekly_reading.py, seo_advisor.py and the other emailing scripts
so every report uses one send path. `send_or_alert` is the whole "send, or say on Slack why
not" step for an email Igor must notice.
"""
from __future__ import annotations

import os
import smtplib
import ssl
import sys
import traceback
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from dotenv import load_dotenv

load_dotenv()

# Use `or` (not getenv defaults): CI passes these as empty strings when the secret is
# unset, and an empty string is not the same as an absent key.
EMAIL_FROM = os.getenv("GMAIL_ADDRESS") or "igormscaldini@gmail.com"
# Gmail app passwords are 16 chars; Google displays them in 4 space-separated groups.
# Strip spaces so the secret works whether pasted with or without them.
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "").replace(" ", "").strip()

TRANSPORT_FIX = (
    "Email send failed. The Gmail API needs the gmail.send scope on the shared Google token — "
    "re-run `python auth_ga4.py` to re-consent, then update the GOOGLE_TOKEN_JSON secret. "
    "(SMTP fallback only works from your local IP.)"
)


def build_mime(subject: str, body: str, to_addr: str, from_label: str, header_tag: str,
               html: str | None = None):
    """`html`: an HTML version of the same message. Mail programs show it and keep `body` as the
    plain-text fallback (multipart/alternative, plain part first)."""
    if html:
        msg = MIMEMultipart("alternative")
        msg.attach(MIMEText(body, "plain", "utf-8"))
        msg.attach(MIMEText(html, "html", "utf-8"))
    else:
        msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = f"{from_label} <{EMAIL_FROM}>"
    msg["To"] = to_addr
    # Marks this as advisor-sent so the reply poller never tries to "answer" our own report.
    msg["X-CT-Advisor"] = header_tag
    return msg


def send_via_gmail_api(
    subject: str, body: str, to_addr: str, from_label: str, header_tag: str, to_inbox: bool = False,
    html: str | None = None,
) -> None:
    """`to_inbox`: Gmail files a message sent from an address to itself under Sent only, with no
    INBOX or UNREAD label (verified 2026-10-02 on every report this repo sends), so it never
    shows up as new mail. Pass True for anything Igor must notice, such as an alert."""
    import base64

    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    from ga4_client import TOKEN_FILE

    creds = Credentials.from_authorized_user_file(str(TOKEN_FILE))
    svc = build("gmail", "v1", credentials=creds, cache_discovery=False)
    raw = base64.urlsafe_b64encode(
        build_mime(subject, body, to_addr, from_label, header_tag, html).as_bytes()).decode()
    sent = svc.users().messages().send(userId="me", body={"raw": raw}).execute()
    if to_inbox:
        try:
            svc.users().messages().modify(
                userId="me", id=sent["id"], body={"addLabelIds": ["INBOX", "UNREAD"]}
            ).execute()
        except Exception as e:  # noqa: BLE001 - the mail is sent; failing here would re-send it by SMTP
            print(f"[warn] sent, but could not move it to the inbox: {e}", file=sys.stderr)


def send_via_smtp(subject: str, body: str, to_addr: str, from_label: str, header_tag: str,
                  html: str | None = None) -> None:
    """Fallback transport (works locally; Google blocks it from cloud IPs)."""
    if not GMAIL_APP_PASSWORD:
        raise RuntimeError("GMAIL_APP_PASSWORD not set")
    ctx = ssl.create_default_context()
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ctx) as server:
        server.login(EMAIL_FROM, GMAIL_APP_PASSWORD)
        server.sendmail(
            EMAIL_FROM, [to_addr], build_mime(subject, body, to_addr, from_label, header_tag, html).as_string()
        )


def send_email(
    subject: str,
    body: str,
    to_addr: str,
    from_label: str = "CT Growth Advisor",
    header_tag: str = "report",
    to_inbox: bool = False,
    html: str | None = None,
) -> None:
    """Try the Gmail API first, then SMTP. Raise with both errors if both fail."""
    extra = {"html": html} if html else {}   # plain-text callers keep the exact call they always made
    try:
        send_via_gmail_api(subject, body, to_addr, from_label, header_tag, to_inbox, **extra)
        return
    except Exception as api_err:  # noqa: BLE001
        print(f"[warn] Gmail API send failed: {api_err}", file=sys.stderr)
        try:
            send_via_smtp(subject, body, to_addr, from_label, header_tag, **extra)
            return
        except Exception as smtp_err:  # noqa: BLE001
            raise RuntimeError(
                f"Gmail API failed ({api_err}); SMTP fallback failed ({smtp_err})"
            ) from smtp_err


def send_or_alert(subject: str, body: str, to_addr: str, *, header_tag: str, label: str,
                  from_label: str = "CT Growth Advisor", extra_fix: str = "", html: str | None = None) -> bool:
    """Email `to_addr`, filed in the inbox as unread; when the email transport itself is down
    (the one thing that cannot email about itself), alert on Slack instead, where `label` names
    the report. Returns whether the email went out; never raises."""
    try:
        send_email(subject, body, to_addr, from_label=from_label, header_tag=header_tag, to_inbox=True,
                   **({"html": html} if html else {}))
        print(f"[email] {label}: sent.", file=sys.stderr)
        return True
    except Exception as e:  # noqa: BLE001
        reason = f"{type(e).__name__}: {e}"
        print(f"[error] {label}: email send failed: {reason}", file=sys.stderr)
        traceback.print_exc()
        if slack_fallback(reason, label, extra_fix):
            print(f"[email] {label}: notified via Slack fallback.", file=sys.stderr)
        return False


def slack_fallback(reason: str, report_label: str, extra_fix: str = "") -> bool:
    """Last resort when email transport is down. Returns True if Slack accepted the message."""
    token = os.getenv("SLACK_BOT_TOKEN", "").strip()
    channel = os.getenv("SLACK_DEFAULT_CHANNEL", "").strip()
    if not token or not channel:
        return False
    import requests

    text = (
        f":warning: {report_label} could not be emailed.\n"
        f"Reason: {reason}\n"
        f"Fix: {TRANSPORT_FIX} {extra_fix}"
    )
    try:
        r = requests.post(
            "https://slack.com/api/chat.postMessage",
            headers={"Authorization": f"Bearer {token}"},
            json={"channel": channel, "text": text},
            timeout=15,
        )
        return r.ok and r.json().get("ok", False)
    except Exception as e:  # noqa: BLE001
        print(f"[warn] slack fallback failed: {e}", file=sys.stderr)
        return False
