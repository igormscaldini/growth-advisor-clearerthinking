#!/usr/bin/env python3
"""Leave an email in Igor's Gmail as a DRAFT, with every link stored exactly as typed. Never sends.

Why this exists: the claude.ai Gmail connector rewrites every address in a draft into a
`google.com/url?q=...&source=gmail&ust=...` redirect that expires a day later (measured 2026-12-26;
CLAUDE.md, the Gmail entry). The Gmail API stores a message as given, so a draft that carries a
link is made here, with the shared Google token, and read back to prove the link survived.

  .venv/bin/python gmail_draft.py --to someone@example.org --subject "..." --body-file body.txt
      --body "..."                 the text itself, for a short email (or --body-file - for stdin)
      --html-file body.html        rich text (linked words); the text stays the plain version
      --cc a@example.org --bcc b@example.org --attach report.pdf     (each can be repeated)
      --reply-to <Gmail message id>   a reply inside that conversation (subject becomes "Re: ...")
  .venv/bin/python gmail_draft.py --check <draft id>
      read any draft back and list the Google redirect addresses in it (exit 1 when there are any)

Exit 0 means the draft exists and its links are the typed ones. Exit 1 means it exists but a link
is missing or was rewritten (the draft id is printed so it can be fixed or deleted).
"""
from __future__ import annotations

import argparse
import base64
import email
import html
import mimetypes
import re
import sys
from email import policy
from email.message import EmailMessage
from pathlib import Path

LINK_RE = re.compile(r"https?://[^\s<>\"']+")
TRAILING = ".,;:!?)]}"
REDIRECT_RE = re.compile(r"^https?://(?:www\.)?google\.[a-z.]+/url\?", re.I)
REPLY_PREFIX_RE = re.compile(r"^\s*((re|fwd?|fw)\s*:\s*)+", re.I)
EM_DASH = "\u2014"


# --- pure -----------------------------------------------------------------------------------
def links(text: str) -> list[str]:
    """Every http(s) address in `text`, once each, in order, without the punctuation after it."""
    found: list[str] = []
    for match in LINK_RE.finditer(text or ""):
        url = match.group(0)
        while url and url[-1] in TRAILING:
            if url[-1] == ")" and url.count("(") >= url.count(")"):
                break    # the bracket belongs to the address, as in .../Mind_(disambiguation)
            url = url[:-1]
        if url and url not in found:
            found.append(url)
    return found


def split_addresses(values) -> list[str]:
    """['a@x.org, b@x.org', 'c@x.org'] -> ['a@x.org', 'b@x.org', 'c@x.org']."""
    return [a.strip() for value in values or [] for a in str(value).split(",") if a.strip()]


def build_message(to, subject: str, body: str, cc=(), bcc=(), html_body: str | None = None,
                  attachments=(), reply: dict | None = None) -> EmailMessage:
    """The email as a MIME message. `attachments` is a list of (file name, bytes); `reply` is what
    `reply_target` returns, and puts the draft inside that conversation."""
    msg = EmailMessage()
    for header, addresses in (("To", to), ("Cc", cc), ("Bcc", bcc)):
        if addresses:
            msg[header] = ", ".join(addresses)
    subject = (subject or "").strip()
    if reply:
        if not subject:
            subject = "Re: " + REPLY_PREFIX_RE.sub("", reply.get("subject") or "").strip()
        if reply.get("message_id"):
            msg["In-Reply-To"] = reply["message_id"]
            msg["References"] = f"{reply.get('references') or ''} {reply['message_id']}".strip()
    msg["Subject"] = subject
    msg.set_content(body.rstrip("\n") + "\n")
    if html_body:
        msg.add_alternative(html_body, subtype="html")
    for name, data in attachments:
        kind = mimetypes.guess_type(name)[0] or "application/octet-stream"
        maintype, subtype = kind.split("/", 1)
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=name)
    return msg


def stored_text(raw: bytes) -> str:
    """What a stored message says: every text part decoded, HTML entities resolved, no attachments."""
    msg = email.message_from_bytes(raw, policy=policy.default)
    parts = []
    for part in msg.walk():
        if part.get_content_maintype() != "text" or part.get_filename():
            continue
        text = part.get_content()
        parts.append(html.unescape(text) if part.get_content_subtype() == "html" else text)
    return "\n".join(parts)


def check_stored(raw: bytes, typed=()) -> dict:
    """Compare a stored draft with what was typed (`typed`: the text and, if any, the HTML).
    `missing`: typed links that are not in the draft as typed. `redirects`: Google redirect
    addresses in the draft that nobody typed."""
    wanted: list[str] = []
    for text in typed:
        for url in links(html.unescape(text or "")):
            if url not in wanted:
                wanted.append(url)
    in_draft = links(stored_text(raw))
    return {"links": wanted,
            "missing": [u for u in wanted if u not in in_draft],
            "redirects": [u for u in in_draft if REDIRECT_RE.match(u) and u not in wanted]}


def dash_problems(**texts) -> list[str]:
    """Igor's rule: no em dashes in anything written for him. Names the parts that have one."""
    return [name for name, text in texts.items() if EM_DASH in (text or "")]


def view_url(account: str, thread_id: str, draft_id: str) -> str:
    """The address that opens the draft in Gmail's compose window."""
    return (f"https://mail.google.com/mail/?authuser={account}#all?compose="
            f"thread-f:{int(thread_id, 16)}%2Bmsg-a:{draft_id}")


# --- Gmail ----------------------------------------------------------------------------------
def reply_target(service, message_id: str) -> dict:
    """Thread and headers of the message a draft answers."""
    got = service.users().messages().get(
        userId="me", id=message_id, format="metadata",
        metadataHeaders=["Message-ID", "References", "Subject"]).execute()
    headers = {h.get("name", "").lower(): h.get("value", "")
               for h in got.get("payload", {}).get("headers", [])}
    return {"thread_id": got.get("threadId"), "message_id": headers.get("message-id", ""),
            "references": headers.get("references", ""), "subject": headers.get("subject", "")}


def stored_draft(service, draft_id: str) -> tuple[bytes, dict]:
    """(the draft exactly as Gmail holds it, its message record)."""
    got = service.users().drafts().get(userId="me", id=draft_id, format="raw").execute()
    message = got.get("message", {})
    return base64.urlsafe_b64decode(message["raw"]), message


def read_text(path: str) -> str:
    return sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Leave an email as a Gmail draft with its links as typed. Never sends.")
    p.add_argument("--to", action="append", default=[])
    p.add_argument("--cc", action="append", default=[])
    p.add_argument("--bcc", action="append", default=[])
    p.add_argument("--subject", default="")
    p.add_argument("--body", help="the text of the email")
    p.add_argument("--body-file", help="a file holding the text ('-' = stdin)")
    p.add_argument("--html-file", help="optional rich-text version")
    p.add_argument("--attach", action="append", default=[], help="a file to attach")
    p.add_argument("--reply-to", help="Gmail id of the message this draft answers")
    p.add_argument("--check", metavar="DRAFT_ID", help="only read this draft back and report rewritten links")
    args = p.parse_args(argv)
    if not args.check and (args.body is None) == (args.body_file is None):
        p.error("give the text with exactly one of --body and --body-file")
    return args


def main(argv=None) -> int:
    args = parse_args(argv)

    import local_ipv4
    local_ipv4.force_ipv4()   # Python's calls to Google hang on this Mac's IPv6 route
    import advisor_inbox

    service = advisor_inbox.gmail_service()
    if args.check:
        try:
            raw, _ = stored_draft(service, args.check)
        except Exception as error:
            if getattr(getattr(error, "resp", None), "status", None) != 404:
                raise
            print(f"No draft {args.check}: it was sent or deleted.")
            return 3
        redirects = check_stored(raw)["redirects"]
        print(f"Google redirect addresses in draft {args.check}: {len(redirects)}")
        for url in redirects:
            print("  " + url)
        return 1 if redirects else 0

    body = args.body if args.body is not None else read_text(args.body_file)
    html_body = read_text(args.html_file) if args.html_file else None
    dashes = dash_problems(subject=args.subject, body=body, html=html_body)
    if dashes:
        print("Nothing created: an em dash in " + ", ".join(dashes) + ". Rewrite it with a comma, colon or period.")
        return 2
    reply = reply_target(service, args.reply_to) if args.reply_to else None
    attachments = [(Path(path).name, Path(path).read_bytes()) for path in args.attach]
    msg = build_message(split_addresses(args.to), args.subject, body, cc=split_addresses(args.cc),
                        bcc=split_addresses(args.bcc), html_body=html_body,
                        attachments=attachments, reply=reply)

    import task_actions
    draft = task_actions.create_gmail_draft(msg, (reply or {}).get("thread_id"))

    raw, message = stored_draft(service, draft["id"])
    result = check_stored(raw, [body, html_body])
    account = service.users().getProfile(userId="me").execute().get("emailAddress", "")
    print(f"draft id: {draft['id']}")
    print(f"open it: {view_url(account, message.get('threadId') or '0', draft['id'])}")
    print(f"links in the email: {len(result['links'])}, stored as typed: "
          f"{len(result['links']) - len(result['missing'])}")
    for url in result["missing"]:
        print("  NOT stored as typed: " + url)
    for url in result["redirects"]:
        print("  Google redirect in the draft: " + url)
    return 1 if result["missing"] or result["redirects"] else 0


if __name__ == "__main__":
    sys.exit(main())
