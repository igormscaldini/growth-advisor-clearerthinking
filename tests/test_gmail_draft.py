"""gmail_draft.py: a draft's links must be stored exactly as typed, and the tool must never send.

No network: the Gmail service is a small in-memory stand-in. Addresses are made up.
"""
import base64
import email
from email import policy
from email.message import EmailMessage
from pathlib import Path

import pytest

import advisor_inbox
import gmail_draft
import task_mac_guard

LINK = "https://app.example.org/posts/6de316e0-71d9-472c-b109-f93c293afecc/edit"
LONG_LINK = "https://example.org/a/very/long/path/" + "segment-" * 20 + "end?x=1&y=two"
REDIRECT = f"https://www.google.com/url?q={LINK}&source=gmail&ust=1798405607331000&sa=E"


# --- links ----------------------------------------------------------------------------------
def test_links_come_out_in_order_without_the_punctuation_after_them():
    text = f"See {LINK}. Then (also https://example.org/b), and https://example.org/c!"
    assert gmail_draft.links(text) == [LINK, "https://example.org/b", "https://example.org/c"]


def test_links_keep_a_bracket_that_belongs_to_the_address_and_list_each_once():
    wiki = "https://en.wikipedia.org/wiki/Mind_(disambiguation)"
    assert gmail_draft.links(f"{wiki} and again {wiki}.") == [wiki]


def test_links_in_html_are_the_href_and_the_visible_address():
    page = f'<p><a href="{LINK}">here</a> or https://example.org/plain</p>'
    assert gmail_draft.links(page) == [LINK, "https://example.org/plain"]


def test_no_links_in_plain_words():
    assert gmail_draft.links("Thank you!") == []
    assert gmail_draft.links("") == []


def test_split_addresses():
    assert gmail_draft.split_addresses(["a@example.org, b@example.org", "c@example.org"]) == [
        "a@example.org", "b@example.org", "c@example.org"]
    assert gmail_draft.split_addresses(None) == []


# --- the message ----------------------------------------------------------------------------
def body_of(msg_bytes: bytes) -> str:
    return email.message_from_bytes(msg_bytes, policy=policy.default).get_body(("plain",)).get_content()


def test_a_plain_email_round_trips_with_its_link_untouched():
    text = f"Hi Travis,\n\nThe draft is here:\n{LINK}\n\nThank you!"
    msg = gmail_draft.build_message(["t@example.org"], "Wrap-up is ready", text)
    parsed = email.message_from_bytes(msg.as_bytes(), policy=policy.default)
    assert parsed["To"] == "t@example.org"
    assert parsed["Subject"] == "Wrap-up is ready"
    assert parsed.get_content_type() == "text/plain"
    assert body_of(msg.as_bytes()) == text + "\n"


def test_a_link_longer_than_a_mail_line_survives_the_encoding():
    """Mail lines are wrapped at 78 characters in transit; the decoded text must still be exact."""
    assert len(LONG_LINK) > 150
    msg = gmail_draft.build_message([], "s", f"Before\n{LONG_LINK}\nAfter")
    assert body_of(msg.as_bytes()) == f"Before\n{LONG_LINK}\nAfter\n"
    assert gmail_draft.check_stored(msg.as_bytes(), [f"Before\n{LONG_LINK}\nAfter"])["missing"] == []


def test_html_cc_bcc_and_an_attachment():
    msg = gmail_draft.build_message(
        ["t@example.org"], "s", f"plain {LINK}", cc=["c@example.org"], bcc=["b@example.org"],
        html_body=f'<p><a href="{LINK}">the draft</a></p>',
        attachments=[("report.pdf", b"%PDF-1.4 fake")])
    parsed = email.message_from_bytes(msg.as_bytes(), policy=policy.default)
    assert parsed["Cc"] == "c@example.org" and parsed["Bcc"] == "b@example.org"
    assert parsed.get_content_type() == "multipart/mixed"
    assert f'href="{LINK}"' in parsed.get_body(("html",)).get_content()
    files = list(parsed.iter_attachments())
    assert [f.get_filename() for f in files] == ["report.pdf"]
    assert files[0].get_content_type() == "application/pdf"
    assert files[0].get_content() == b"%PDF-1.4 fake"


def test_a_reply_carries_the_thread_headers_and_one_re():
    reply = {"thread_id": "abc", "message_id": "<m2@mail.example>", "references": "<m1@mail.example>",
             "subject": "RE: Fwd: Re: Budget"}
    msg = gmail_draft.build_message(["t@example.org"], "", "ok", reply=reply)
    assert msg["Subject"] == "Re: Budget"
    assert msg["In-Reply-To"] == "<m2@mail.example>"
    assert msg["References"] == "<m1@mail.example> <m2@mail.example>"


def test_a_reply_keeps_a_subject_that_was_given():
    reply = {"message_id": "<m@mail.example>", "references": "", "subject": "Budget"}
    msg = gmail_draft.build_message([], "Something else", "ok", reply=reply)
    assert msg["Subject"] == "Something else"
    assert msg["References"] == "<m@mail.example>"


# --- reading a stored draft back ------------------------------------------------------------
def stored(body: str, html_body: str = None) -> bytes:
    msg = EmailMessage()
    msg["Subject"] = "s"
    msg.set_content(body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")
    return msg.as_bytes()


def test_a_faithful_draft_passes():
    typed = f"Here: {LINK}"
    assert gmail_draft.check_stored(stored(typed), [typed, None]) == {
        "links": [LINK], "missing": [], "redirects": []}


def test_a_link_turned_into_a_redirect_is_missing_and_reported():
    """What the Gmail connector did to a plain-text draft on 2026-12-26."""
    result = gmail_draft.check_stored(stored(f"Here: {REDIRECT}"), [f"Here: {LINK}"])
    assert result["missing"] == [LINK]
    assert result["redirects"] == [REDIRECT]


def test_a_redirect_hidden_behind_clean_looking_text_is_reported():
    """What it did to an HTML draft: the visible text is the address, the href is the redirect.
    In HTML the & of an address is written &amp;, which must not hide it."""
    page = f'<a href="{REDIRECT.replace("&", "&amp;")}">{LINK}</a>'
    result = gmail_draft.check_stored(stored("see the page", page), [f"see {LINK}"])
    assert result["missing"] == []
    assert result["redirects"] == [REDIRECT]


def test_a_google_redirect_someone_typed_is_not_a_fault():
    assert gmail_draft.check_stored(stored(f"odd but mine: {REDIRECT}"), [f"odd but mine: {REDIRECT}"]) == {
        "links": [REDIRECT], "missing": [], "redirects": []}


def test_a_link_inside_an_attached_text_file_is_not_the_email():
    msg = EmailMessage()
    msg.set_content("no link here")
    msg.add_attachment(f"notes {REDIRECT}".encode(), maintype="text", subtype="plain", filename="notes.txt")
    assert gmail_draft.check_stored(msg.as_bytes())["redirects"] == []


def test_dash_problems_names_the_part():
    assert gmail_draft.dash_problems(subject="fine", body="a \u2014 b", html=None) == ["body"]
    assert gmail_draft.dash_problems(subject="a, b", body="1 to 2") == []


def test_view_url_turns_the_thread_id_into_a_number():
    assert gmail_draft.view_url("me@example.org", "ff", "r12") == (
        "https://mail.google.com/mail/?authuser=me@example.org#all?compose=thread-f:255%2Bmsg-a:r12")


# --- the whole run, against a stand-in for Gmail ---------------------------------------------
class _Call:
    def __init__(self, run):
        self.run = run

    def execute(self):
        return self.run()


class FakeGmail:
    """Enough of the Gmail client for the tool: drafts.create, drafts.get, messages.get, getProfile.
    `on_store` lets a test tamper with a draft the way a rewriting middleman would."""

    def __init__(self, on_store=None):
        self.stored = {}
        self.on_store = on_store
        self.sent = 0

    def users(self):
        return self

    def drafts(self):
        return self

    def messages(self):
        return _Messages()

    def getProfile(self, userId):
        return _Call(lambda: {"emailAddress": "me@example.org"})

    def create(self, userId, body):
        def run():
            raw = base64.urlsafe_b64decode(body["message"]["raw"])
            if self.on_store:
                raw = self.on_store(raw)
            draft_id = f"r{len(self.stored) + 1}"
            self.stored[draft_id] = {"raw": raw, "threadId": body["message"].get("threadId", "1f")}
            return {"id": draft_id, "message": {"id": "m1"}}
        return _Call(run)

    def get(self, userId, id, format):
        record = self.stored[id]
        return _Call(lambda: {"id": id, "message": {
            "id": "m1", "threadId": record["threadId"],
            "raw": base64.urlsafe_b64encode(record["raw"]).decode()}})

    def send(self, *args, **kwargs):   # must never be reached
        self.sent += 1
        raise AssertionError("the tool tried to send")


class _Messages:
    def get(self, userId, id, format, metadataHeaders):
        return _Call(lambda: {"threadId": "2a", "payload": {"headers": [
            {"name": "Message-ID", "value": "<orig@mail.example>"},
            {"name": "Subject", "value": "Budget"}]}})


def like_the_connector(raw: bytes) -> bytes:
    msg = email.message_from_bytes(raw, policy=policy.default)
    body = msg.get_body(("plain",)).get_content()
    for url in gmail_draft.links(body):
        body = body.replace(url, f"https://www.google.com/url?q={url}&source=gmail&ust=1&sa=E")
    out = EmailMessage()
    out["To"], out["Subject"] = msg["To"], msg["Subject"]
    out.set_content(body)
    return out.as_bytes()


@pytest.fixture
def gmail(monkeypatch):
    fake = FakeGmail()
    monkeypatch.setattr(advisor_inbox, "gmail_service", lambda: fake)
    return fake


def test_main_creates_one_faithful_draft(gmail, capsys):
    code = gmail_draft.main(["--to", "t@example.org", "--subject", "Ready", "--body", f"Here:\n{LINK}\n\nThanks!"])
    out = capsys.readouterr().out
    assert code == 0
    assert list(gmail.stored) == ["r1"]
    assert body_of(gmail.stored["r1"]["raw"]) == f"Here:\n{LINK}\n\nThanks!\n"
    assert "links in the email: 1, stored as typed: 1" in out
    assert "thread-f:31%2Bmsg-a:r1" in out          # 0x1f = 31
    assert gmail.sent == 0


def test_main_reads_the_text_from_a_file_and_attaches(gmail, tmp_path):
    (tmp_path / "body.txt").write_text(f"See {LINK}", encoding="utf-8")
    (tmp_path / "data.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    code = gmail_draft.main(["--to", "t@example.org,u@example.org", "--subject", "s",
                             "--body-file", str(tmp_path / "body.txt"), "--attach", str(tmp_path / "data.csv")])
    parsed = email.message_from_bytes(gmail.stored["r1"]["raw"], policy=policy.default)
    assert code == 0
    assert parsed["To"] == "t@example.org, u@example.org"
    assert [f.get_filename() for f in parsed.iter_attachments()] == ["data.csv"]


def test_main_writes_a_reply_into_the_conversation(gmail):
    code = gmail_draft.main(["--reply-to", "18c0ffee", "--body", "Sounds good, thanks!"])
    parsed = email.message_from_bytes(gmail.stored["r1"]["raw"], policy=policy.default)
    assert code == 0
    assert gmail.stored["r1"]["threadId"] == "2a"
    assert parsed["Subject"] == "Re: Budget"
    assert parsed["In-Reply-To"] == "<orig@mail.example>"


def test_main_fails_when_the_stored_draft_has_a_rewritten_link(monkeypatch, capsys):
    fake = FakeGmail(on_store=like_the_connector)
    monkeypatch.setattr(advisor_inbox, "gmail_service", lambda: fake)
    code = gmail_draft.main(["--to", "t@example.org", "--subject", "s", "--body", f"Here: {LINK}"])
    out = capsys.readouterr().out
    assert code == 1
    assert "NOT stored as typed: " + LINK in out
    assert "Google redirect in the draft" in out


def test_main_refuses_an_em_dash_and_creates_nothing(gmail, capsys):
    code = gmail_draft.main(["--to", "t@example.org", "--subject", "s", "--body", "one \u2014 two"])
    assert code == 2
    assert gmail.stored == {}
    assert "em dash in body" in capsys.readouterr().out


def test_check_mode_reports_redirects_in_an_existing_draft(gmail, capsys):
    gmail.stored["r9"] = {"raw": stored(f"Here: {REDIRECT}"), "threadId": "1"}
    assert gmail_draft.main(["--check", "r9"]) == 1
    assert REDIRECT in capsys.readouterr().out
    gmail.stored["r8"] = {"raw": stored(f"Here: {LINK}"), "threadId": "1"}
    assert gmail_draft.main(["--check", "r8"]) == 0


def test_check_mode_says_so_when_the_draft_is_gone(gmail, capsys, monkeypatch):
    class Gone(Exception):
        resp = type("Resp", (), {"status": 404})()

    def missing(service, draft_id):
        raise Gone()

    monkeypatch.setattr(gmail_draft, "stored_draft", missing)
    assert gmail_draft.main(["--check", "r404"]) == 3
    assert "sent or deleted" in capsys.readouterr().out


def test_check_mode_does_not_hide_other_failures(gmail, monkeypatch):
    def broken(service, draft_id):
        raise RuntimeError("no network")

    monkeypatch.setattr(gmail_draft, "stored_draft", broken)
    with pytest.raises(RuntimeError):
        gmail_draft.main(["--check", "r1"])


def test_the_text_must_come_from_exactly_one_place(gmail):
    with pytest.raises(SystemExit):
        gmail_draft.main(["--to", "t@example.org"])
    with pytest.raises(SystemExit):
        gmail_draft.main(["--body", "a", "--body-file", "b.txt"])


# --- what the tool may never do ---------------------------------------------------------------
def test_the_source_has_no_send_call():
    source = Path(gmail_draft.__file__).read_text(encoding="utf-8")
    assert ".send(" not in source and "send_email" not in source and "messages().send" not in source


def test_an_email_task_session_needs_a_yes_before_it_writes_a_draft():
    """A Gmail draft leaves the Mac, so the Mac task runner's guard treats the tool as outward."""
    command = ".venv/bin/python gmail_draft.py --to t@example.org --subject s --body hello"
    assert any(__import__("re").search(pattern, command, __import__("re").S)
               for pattern, _ in task_mac_guard.OUTWARD_BASH)
