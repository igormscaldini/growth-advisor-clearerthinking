"""Accountability partner introductions for the Overcoming Procrastination workshop (Nov 24, 2026).

One intro a month, a new partner each time. The rounds are in ROUNDS: "Dec 1" (sent) and "Jan 4" (sent early, on Jan 2, 2027). The steps of a
round, run by hand or by .github/workflows/accountability-pairs.yml:

  match  reads the round's provisional tab of the pairing sheet ("Dec 1", "Jan 1"), keeps every pair whose two people
         are still opted in and have not been partners in an earlier round, pairs anyone new or left without a partner
         (Claude reads their projects, as in the hand matching; a plain word-overlap matcher if that fails), and writes
         the tab "<round> (to send)". Unticking "Send" on a row holds that pair.
  draft  (rounds from Jan 4 on) leaves one Gmail DRAFT per ticked row, under the label "Accountability intros
         (<round>)", and writes its id in the row's "Draft id". Igor can read and edit the drafts; a deleted draft is a
         held pair.
  send   (from the round's send time, Jan 4 at 12pm ET, and for three days after) sends each ticked row that has no
         "Sent at": its
         draft when the row has one, else an email built from the round's text. One email per pair, To the two (or
         three) people only, From igor@clearerthinking.org (a verified Gmail send-as alias). A row is not sent when
         someone in it is on the "Not paired" tab by then, when its draft is gone, or when the draft's recipients are
         no longer the row's people. "Sent at" is written right after each email, so a re-run never sends a pair twice.
         Igor gets a summary.

Nobody meets the same partner twice: the pairs that met are read from the earlier rounds' to-send tabs (rows with
"Sent at"), and a plan that repeats one is refused.

Who is in: the LATEST GuidedTrack row per email (program 39185) has accountabilityOptIn = 1 and a gender answer
(`partnerGenderAnswer`, the raw answer: the derived `partnerGender` is blank for 12 real opt-ins), minus every email on
the sheet's "Not paired" tab, test addresses, and addresses beehiiv marks invalid. Women with women, men with men.

The intro text of "Dec 1" is the Google Doc INTRO_DOC (first line "Subject: ..."), fetched at send time, with
bots/accountability_intro_email.txt as the fallback copy; later rounds name their own file in ROUNDS.

This repo's Actions logs are PUBLIC: print counts only, never an address or a project.

    python accountability_pairs.py match --round "Jan 4" [--force]   # writes the to-send tab (replaces it with --force)
    python accountability_pairs.py draft --round "Jan 4" [--force]   # Gmail drafts (--force rebuilds the unsent ones)
    python accountability_pairs.py send --round "Jan 4" [--dry-run]  # waits for the round's day unless --now
    python accountability_pairs.py send --round due                  # what the schedule runs: the round that is due
    python accountability_pairs.py test --round "Jan 4" --to you@example.com  # preview tab + ONE sample email
"""
from __future__ import annotations

import argparse
import base64
import csv
import io
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText
from pathlib import Path

ROOT = Path(__file__).parent
GT_PROGRAM_ID = 39185
SHEET_ENV = "ACCOUNTABILITY_SHEET_ID"
INTRO_DOC = "1vXSeEnBRequ8nATxQIGQe0Lf7tfyU3PQQBDeTGpjipE"
FALLBACK_TEMPLATE = ROOT / "bots" / "accountability_intro_email.txt"
FROM_HEADER = "Igor Scaldini <igor@clearerthinking.org>"
IGOR = "igormscaldini@gmail.com"
# One entry per round. send_at: when its intros go out (US Eastern is UTC-5 in winter: Dec 1 went at 9am ET, Jan 4
# was set for 12pm ET, Igor's choice of 2026-12-26, and went out by hand on Jan 2 on his word). reviewed: the
# provisional tab the matching starts from. after: the rounds whose partners must not meet again. template: the repo
# file with the intro text (None = the Google Doc INTRO_DOC). drafts: whether the round goes through Gmail drafts.
ROUNDS = {
    "Dec 1": {"send_at": datetime(2026, 12, 1, 14, 0, tzinfo=timezone.utc), "reviewed": "Dec 1", "after": (),
              "template": None, "drafts": False},
    "Jan 4": {"send_at": datetime(2027, 1, 4, 17, 0, tzinfo=timezone.utc), "reviewed": "Jan 1", "after": ("Dec 1",),
              "template": ROOT / "bots" / "accountability_intro_email_jan.txt", "drafts": True},
}
SEND_WINDOW = timedelta(days=3)  # a schedule that fires again a year later finds the round closed
EARLY = timedelta(minutes=10)    # a run that starts this close to the send time waits for it, so it sends on the dot
TEST_MARKERS = ("igormscaldini", "+qa", "+healthcheck")
MAX_EMAILS = 150  # far above one round (~91); a bug that multiplies rows stops here instead of mailing people
SEND_HEADERS = ["Pair", "Group", "Person A", "Person B", "Person C", "Project A", "Project B", "Project C",
                "Match", "Why", "Check", "Send", "Sent at"]
DRAFT_HEADER = "Draft id"  # the column after SEND_HEADERS (N); the Dec 1 tab was written without it
PEOPLE_COLUMNS = ("Person A", "Person B", "Person C")
ADDRESS = re.compile(r"[A-Za-z0-9._%+\-']+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
GROUPS = {"Woman": "Women", "Man": "Men"}


# --- who is in (pure) -----------------------------------------------------------------------------------------------

def norm(email: str) -> str:
    return (email or "").strip().lower()


def is_test(email: str) -> bool:
    return any(m in norm(email) for m in TEST_MARKERS)


def eligible_people(rows: list[dict], excluded: set[str]) -> dict[str, dict]:
    """email -> {email, gender, project} for everyone whose latest finished sign-up asks for a partner.
    A row counts as a sign-up when accountabilityOptIn is "0" or "1"; the newest one per email decides, so a later
    "no" removes an earlier "yes". The project is the newest non-empty one that person wrote."""
    by_email: dict[str, list[dict]] = {}
    for r in rows:
        if (r.get("accountabilityOptIn") or "") in ("0", "1") and norm(r.get("signupEmail")):
            by_email.setdefault(norm(r["signupEmail"]), []).append(r)
    out = {}
    for e, rs in by_email.items():
        rs.sort(key=lambda r: r.get("Time Started (UTC)") or "")
        last = rs[-1]
        gender = (last.get("partnerGenderAnswer") or "").strip()
        if last["accountabilityOptIn"] != "1" or gender not in GROUPS or e in excluded or is_test(e):
            continue
        project = next((re.sub(r"\s+", " ", r.get("projectToWorkOn") or "").strip()
                        for r in reversed(rs) if (r.get("projectToWorkOn") or "").strip()), "")
        out[e] = {"email": (last.get("signupEmail") or "").strip(), "gender": gender, "project": project}
    return out


def met_pairs(sent_rows: list[dict]) -> set[frozenset]:
    """Every two people who were in one intro that went out: the rows of an earlier round's to-send tab with
    "Sent at" filled. A group of three counts as three pairs; a held row (never sent) as none."""
    out: set[frozenset] = set()
    for r in sent_rows:
        if (r.get("Sent at") or "").strip():
            es = [norm(r.get(k)) for k in PEOPLE_COLUMNS if norm(r.get(k))]
            out |= {frozenset((a, b)) for i, a in enumerate(es) for b in es[i + 1:]}
    return out


def meets_again(emails: list[str], previous: set[frozenset]) -> bool:
    """True when two of these people have been partners before."""
    return any(frozenset((a, b)) in previous for i, a in enumerate(emails) for b in emails[i + 1:])


def keep_pairs(reviewed: list[dict], people: dict[str, dict],
               previous: set[frozenset] = frozenset()) -> tuple[list[dict], list[str]]:
    """Reviewed pairs ({"emails": [...], ...}) whose members are all still eligible, of one gender, and have not been
    partners before. Returns the kept pairs and the emails of eligible people not in any kept pair (new sign-ups,
    partners of people who left, and pairs that already met)."""
    kept, used = [], set()
    for p in reviewed:
        es = [norm(e) for e in p["emails"] if norm(e)]
        if len(es) >= 2 and all(e in people and e not in used for e in es) \
                and len({people[e]["gender"] for e in es}) == 1 and not meets_again(es, previous):
            kept.append({**p, "emails": es})
            used.update(es)
    return kept, [e for e in people if e not in used]


def tokens(text: str) -> set[str]:
    stop = {"the", "and", "for", "my", "to", "a", "of", "on", "in", "i", "it", "is", "with", "that", "this", "an",
            "or", "at", "be", "do", "get", "more", "some", "keep", "putting", "off", "working", "work", "finally"}
    return {w for w in re.findall(r"[a-z]+", text.lower()) if len(w) > 2 and w not in stop}


def overlap(a: str, b: str) -> float:
    ta, tb = tokens(a), tokens(b)
    return len(ta & tb) / len(ta | tb) if ta and tb else 0.0


def fallback_pairs(emails: list[str], people: dict[str, dict], kept: list[dict],
                   previous: set[frozenset] = frozenset()) -> list[dict]:
    """Deterministic matcher for when Claude is unavailable: per gender, people who named a project are paired greedily
    by word overlap, the others with each other; one person left over joins the kept pair of their gender whose
    projects overlap theirs most (a group of three). Never pairs two people who were partners before; raises when
    that cannot be avoided."""
    new: list[dict] = []
    for g in GROUPS:
        pool = sorted(e for e in emails if people[e]["gender"] == g)
        with_p = [e for e in pool if people[e]["project"]]
        rest = [e for e in pool if not people[e]["project"]]
        while with_p:
            a = with_p.pop(0)
            free = [x for x in with_p if frozenset((a, x)) not in previous]
            if not free:
                rest.insert(0, a)  # nobody with a project left for this person: pair them in the next pass
                continue
            b = max(free, key=lambda x: overlap(people[a]["project"], people[x]["project"]))
            with_p.remove(b)
            new.append({"emails": [a, b], "match": "Loose", "why": "Matched by shared words in the projects"})
        while len(rest) > 1:
            a = rest.pop(0)
            free = [x for x in rest if frozenset((a, x)) not in previous]
            if not free:
                raise RuntimeError(f"no partner left in group {GROUPS[g]} who is new to this person")
            rest.remove(free[0])
            new.append({"emails": [a, free[0]], "match": "No project", "why": "Paired without a project to match on"})
        if rest:
            attach_single(rest[0], people, kept + new, previous)
    return new


def attach_single(email: str, people: dict, pairs: list[dict], previous: set[frozenset] = frozenset()) -> None:
    """Add one person to the two-person pair of the same gender with the closest projects (makes a group of three),
    leaving out pairs that hold one of their earlier partners."""
    g = people[email]["gender"]
    cands = [p for p in pairs if len(p["emails"]) == 2 and people[p["emails"][0]]["gender"] == g
             and not meets_again([email, *p["emails"]], previous)]
    if not cands:
        raise RuntimeError(f"no pair to join for a leftover person in group {GROUPS[g]}")
    best = max(cands, key=lambda p: max(overlap(people[email]["project"], people[e]["project"]) for e in p["emails"]))
    best["emails"].append(email)
    best["why"] = (best.get("why") or "") + " (group of three: odd number of people)"


def validate_plan(pairs: list[dict], people: dict[str, dict], previous: set[frozenset] = frozenset()) -> None:
    """Raise unless every eligible person is in exactly one group of two or three people of one gender, nobody
    ineligible is in, and no two people meet again."""
    seen: list[str] = []
    for p in pairs:
        es = p["emails"]
        if not 2 <= len(es) <= 3:
            raise ValueError(f"group of {len(es)}")
        if any(e not in people for e in es):
            raise ValueError("someone in the plan is not an eligible opt-in")
        if len({people[e]["gender"] for e in es}) != 1:
            raise ValueError("a group mixes genders")
        if meets_again(es, previous):
            raise ValueError("two people would meet again")
        seen += es
    if len(seen) != len(set(seen)):
        raise ValueError("someone is in two groups")
    if set(seen) != set(people):
        raise ValueError(f"{len(set(people) - set(seen))} eligible people left out")


# --- matching with Claude --------------------------------------------------------------------------------------------

CLAUDE_SYSTEM = """You match accountability partners for a workshop on overcoming procrastination. Each person wrote
the project they keep putting off (or nothing). Pair people whose projects are most alike, so they can relate to each
other's work: same kind of project first (a thesis with a thesis, a book with a book, a job search with a job search),
then the same broad area (academic, writing, career, creative, home, finances, admin, work tasks). People with no
project go with each other. Only pair people within the list you are given. Also flag anyone whose project suggests
they may be under 18 (for example applying to university or college, high-school exams).
Answer with JSON only."""


def claude_pairs(emails: list[str], people: dict[str, dict], kept: list[dict],
                 previous: set[frozenset] = frozenset()) -> list[dict]:
    """Pair the leftovers with Claude, one gender at a time. People are sent as numbers with their project only (no
    address). A single leftover joins a kept pair that Claude picks. Claude is told which people were partners
    before; the caller still checks the plan (validate_plan). Raises if the reply is unusable."""
    import advisor_memory as mem

    new: list[dict] = []
    for g, label in GROUPS.items():
        pool = [e for e in emails if people[e]["gender"] == g]
        if not pool:
            continue
        ids = {str(i + 1): e for i, e in enumerate(pool)}
        listing = "\n".join(f'{i}: {people[e]["project"] or "(no project)"}' for i, e in ids.items())
        pairs_of_g = [p for p in kept if len(p["emails"]) == 2 and people[p["emails"][0]]["gender"] == g]
        existing = "\n".join(f'P{k + 1}: {people[p["emails"][0]]["project"] or "(no project)"} / '
                             f'{people[p["emails"][1]]["project"] or "(no project)"}' for k, p in enumerate(pairs_of_g))
        met = [f"{i} and {j}" for i, a in ids.items() for j, b in ids.items()
               if int(i) < int(j) and frozenset((a, b)) in previous]
        no_join = [f"{i} with P{k + 1}" for i, a in ids.items() for k, q in enumerate(pairs_of_g)
                   if meets_again([a, *q["emails"]], previous)] if len(pool) % 2 else []
        user = (f"People to pair ({label}):\n{listing}\n\n"
                + (f"These people were partners in an earlier round and must NOT be paired again: {'; '.join(met)}\n\n"
                   if met else "")
                + (f"There is an odd number, so exactly one person joins one of these existing pairs:\n{existing}\n\n"
                   if len(pool) % 2 else "")
                + (f"Not allowed, because they were partners before: {'; '.join(no_join)}\n\n" if no_join else "")
                + 'Reply as {"pairs": [{"a": "1", "b": "2", "match": "Strong|Medium|Loose|No project", '
                  '"why": "few words on what they share"}], "join": {"person": "5", "pair": "P3"} or null, '
                  '"possible_minors": ["3"]}')
        text = mem.claude_text(CLAUDE_SYSTEM, user)
        data = json.loads(text[text.find("{"): text.rfind("}") + 1])
        minors = {ids[i] for i in data.get("possible_minors") or [] if i in ids}
        placed = []
        for q in data.get("pairs") or []:
            a, b = ids[str(q["a"])], ids[str(q["b"])]
            why = re.sub(r"\s*[\u2014\u2013]\s*", ": ", q.get("why") or "")  # Igor's rule: no em dashes
            new.append({"emails": [a, b], "match": q.get("match") or "Medium", "why": why,
                        "minor": bool(minors & {a, b})})
            placed += [a, b]
        if len(pool) % 2:
            j = data.get("join") or {}
            single = ids[str(j["person"])]
            target = pairs_of_g[int(str(j["pair"]).lstrip("P")) - 1]
            target["emails"].append(single)
            target["why"] = (target.get("why") or "") + " (group of three: odd number of people)"
            target["minor"] = target.get("minor") or single in minors
            placed.append(single)
        if sorted(placed) != sorted(pool):
            raise ValueError("Claude's pairing does not cover every leftover exactly once")
    return new


# --- the intro email (pure) ------------------------------------------------------------------------------------------

def parse_template(text: str) -> tuple[str, str]:
    """(subject, body) from the Doc's plain-text export: first non-empty line 'Subject: ...', then the body. Bullets
    become '•', runs of blank lines collapse to one."""
    lines = text.replace("﻿", "").replace("\r\n", "\n").split("\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    if not lines or not lines[0].lower().startswith("subject:"):
        raise ValueError("the intro template must start with 'Subject: ...'")
    subject = lines[0].split(":", 1)[1].strip()
    body = "\n".join(re.sub(r"^\s*\*\s+", "• ", ln).rstrip() for ln in lines[1:])
    body = re.sub(r"\n{3,}", "\n\n", body).strip() + "\n"
    if len(body) < 200:
        raise ValueError("the intro template body looks empty")
    return subject, body


def body_for(body: str, n: int) -> str:
    """The template speaks to two people; adjust it for a group of three."""
    if n == 2:
        return body
    return (body.replace("You both said yes", "You all said yes")
                .replace("introduces the two of you", "introduces the three of you")
                .replace("You're both on it", "You're all on it")
                .replace("you both can decide", "you can all decide")
                .replace("unless you both want them", "unless you all want them")
                .replace("someone new", "new people"))


def build_message(subject: str, body: str, to: list[str], round_name: str) -> MIMEText:
    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = FROM_HEADER
    msg["To"] = ", ".join(to)
    msg["X-CT-Accountability"] = round_name
    return msg


def seconds_to_wait(round_name: str, now: datetime) -> float | None:
    """0 while the round's send window is open (from its send time, for SEND_WINDOW); the seconds left when the
    send time is at most EARLY away; None otherwise (too early, or the round is closed)."""
    at = ROUNDS[round_name]["send_at"]
    if at <= now < at + SEND_WINDOW:
        return 0.0
    return (at - now).total_seconds() if at - EARLY <= now < at else None


def send_due(round_name: str, now: datetime) -> bool:
    return seconds_to_wait(round_name, now) == 0


def due_round(now: datetime) -> str | None:
    """The round that a run starting now would send, if any (what the scheduled runs ask for with --round due)."""
    return next((name for name in ROUNDS if seconds_to_wait(name, now) is not None), None)


def draft_label(round_name: str) -> str:
    return f"Accountability intros ({round_name})"


def send_decision(emails: list[str], draft_to: list[str] | None, has_draft: bool, not_paired: set[str]) -> str:
    """What to do with one ticked row that has no "Sent at":
    "blocked"  someone in it is on the "Not paired" tab by now;
    "gone"     its draft is no longer in Gmail (Igor deleted it, which holds the pair, or sent it by hand);
    "changed"  the draft's recipients are not exactly the row's people (never guess which is right);
    "send"     otherwise. `draft_to` is None when the row has no draft or the draft is gone."""
    if any(norm(e) in not_paired for e in emails):
        return "blocked"
    if not has_draft:
        return "send"
    if draft_to is None:
        return "gone"
    return "send" if sorted(norm(e) for e in draft_to) == sorted(norm(e) for e in emails) else "changed"


# --- I/O -------------------------------------------------------------------------------------------------------------

def _creds():
    import secrets_loader
    from google.oauth2.credentials import Credentials
    secrets_loader.materialize_ci_secrets()
    return Credentials.from_authorized_user_file(str(ROOT / "secrets" / "ga4-token.json"))


def sheets():
    from googleapiclient.discovery import build
    return build("sheets", "v4", credentials=_creds(), cache_discovery=False).spreadsheets()


def gmail():
    from googleapiclient.discovery import build
    return build("gmail", "v1", credentials=_creds(), cache_discovery=False)


def sheet_id() -> str:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    sid = os.getenv(SHEET_ENV, "").strip()
    if not sid:
        raise SystemExit(f"{SHEET_ENV} is not set")
    return sid


def read_tab(svc, sid: str, tab: str) -> list[list[str]]:
    return svc.values().get(spreadsheetId=sid, range=f"'{tab}'!A1:Z500").execute().get("values", [])


def tab_exists(svc, sid: str, tab: str) -> bool:
    meta = svc.get(spreadsheetId=sid, fields="sheets.properties.title").execute()
    return any(s["properties"]["title"] == tab for s in meta["sheets"])


def records(values: list[list[str]]) -> list[dict]:
    if not values:
        return []
    head = values[0]
    return [{h: (r[i] if i < len(r) else "") for i, h in enumerate(head)} for r in values[1:]]


def gt_rows() -> list[dict]:
    import requests
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    r = requests.get(f"https://www.guidedtrack.com/programs/{GT_PROGRAM_ID}/exports?export_format=csv",
                     auth=(os.environ["GUIDED_TRACK_USERNAME"], os.environ["GUIDED_TRACK_PASSWORD"]), timeout=600)
    r.raise_for_status()
    csv.field_size_limit(10 ** 9)
    return list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig", "replace").replace("\0", ""))))


def invalid_in_beehiiv(emails: list[str]) -> set[str]:
    """Addresses beehiiv has marked invalid (hard bounces); an intro to them would leave the partner alone."""
    import urllib.parse
    import requests
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    key, pub = os.getenv("BEEHIIV_API_KEY"), os.getenv("BEEHIIV_PUB_CLEARER_THINKING")
    if not key or not pub:
        print("[warn] no beehiiv credentials: invalid-address check skipped")
        return set()
    bad = set()
    for e in emails:
        r = requests.get(f"https://api.beehiiv.com/v2/publications/{pub}/subscriptions/by_email/"
                         f"{urllib.parse.quote(e, safe='')}", headers={"Authorization": f"Bearer {key}"}, timeout=60)
        if r.status_code == 200 and (r.json().get("data") or {}).get("status") == "invalid":
            bad.add(e)
        time.sleep(0.15)
    return bad


def intro_template(round_name: str) -> tuple[tuple[str, str], str]:
    """((subject, body), where it came from). A round with its own file uses it; "Dec 1" reads the Google Doc."""
    own = ROUNDS[round_name]["template"]
    if own:
        return parse_template(own.read_text()), f"the repo file {own.name}"
    import requests
    try:
        r = requests.get(f"https://docs.google.com/document/d/{INTRO_DOC}/export?format=txt", timeout=60)
        r.raise_for_status()
        return parse_template(r.content.decode("utf-8-sig")), "the Google Doc"
    except Exception as e:  # noqa: BLE001
        print(f"[warn] could not read the intro Doc ({type(e).__name__}); using the repo copy")
        return parse_template(FALLBACK_TEMPLATE.read_text()), "the repo copy (the Doc could not be read)"


def notify(subject: str, body: str) -> None:
    import email_transport
    email_transport.send_email(subject, body, IGOR, from_label="Accountability bot",
                               header_tag="accountability", to_inbox=True)


# --- the steps -------------------------------------------------------------------------------------------------------

def not_paired(svc, sid: str) -> set[str]:
    """Every address on the sheet's "Not paired" tab: people who must get no intro."""
    return {norm(r[0]) for r in read_tab(svc, sid, "Not paired")[1:] if r and "@" in r[0]}


def match(round_name: str, tab: str, force: bool = False) -> dict:
    cfg = ROUNDS[round_name]
    svc, sid = sheets(), sheet_id()
    if tab_exists(svc, sid, tab) and not force:
        print(f"'{tab}' already exists: matching skipped (pass --force to rebuild it)")
        return {"skipped": True}
    people = eligible_people(gt_rows(), not_paired(svc, sid))
    bad = invalid_in_beehiiv(sorted(people))
    for e in bad:
        people.pop(e)
    previous: set[frozenset] = set()
    for earlier in cfg["after"]:
        previous |= met_pairs(records(read_tab(svc, sid, f"{earlier} (to send)")))
    reviewed = []
    for r in records(read_tab(svc, sid, cfg["reviewed"])):
        reviewed.append({"emails": [r.get(k, "") for k in PEOPLE_COLUMNS],
                         "match": r.get("Match", ""), "why": r.get("Why", ""), "check": r.get("Check", ""),
                         "minor": "under 18" in (r.get("Check") or "")})
    kept, leftovers = keep_pairs(reviewed, people, previous)
    method = "none needed"
    new: list[dict] = []
    if leftovers:
        try:
            new = claude_pairs(leftovers, people, kept, previous)
            method = "Claude"
            validate_plan(kept + new, people, previous)
        except Exception as e:  # noqa: BLE001
            print(f"[warn] Claude matching failed ({type(e).__name__}); using the word-overlap matcher")
            kept, _ = keep_pairs(reviewed, people, previous)  # undo any group of three Claude made
            new = fallback_pairs(leftovers, people, kept, previous)
            method = "word overlap (Claude failed)"
    plan = kept + new
    validate_plan(plan, people, previous)
    plan.sort(key=lambda p: (people[p["emails"][0]]["gender"] != "Woman", p in kept))
    today = datetime.now(timezone.utc)
    rows = [SEND_HEADERS + [DRAFT_HEADER]]
    for i, p in enumerate(plan, 1):
        es = p["emails"] + [""] * (3 - len(p["emails"]))
        check = p.get("check") or ""
        if p.get("minor") and "under 18" not in check:
            check = (check + "; " if check else "") + "may be under 18 (check before sending)"
        if p not in kept:
            check = (check + "; " if check else "") + f"new pair, matched on {today:%b} {today.day}"
        rows.append([i, GROUPS[people[p["emails"][0]]["gender"]], *[people[e]["email"] if e else "" for e in es],
                     *[people[e]["project"] if e else "" for e in es], p.get("match") or "", p.get("why") or "",
                     check, not p.get("minor"), "", ""])
    write_tab(svc, sid, tab, rows)
    held = sum(1 for r in rows[1:] if r[11] is False)
    return {"pairs": len(plan), "people": len(people), "kept": len(kept), "new": len(new), "method": method,
            "invalid": len(bad), "held": held, "trios": sum(1 for p in plan if len(p["emails"]) == 3),
            "met_before": len(previous)}


def write_tab(svc, sid: str, tab: str, rows: list[list]) -> None:
    if tab_exists(svc, sid, tab):
        svc.values().clear(spreadsheetId=sid, range=f"'{tab}'").execute()
    else:
        svc.batchUpdate(spreadsheetId=sid, body={"requests": [{"addSheet": {"properties": {
            "title": tab, "gridProperties": {"frozenRowCount": 1}}}}]}).execute()
    svc.values().update(spreadsheetId=sid, range=f"'{tab}'!A1", valueInputOption="RAW",
                        body={"values": rows}).execute()
    gid = next(s["properties"]["sheetId"] for s in svc.get(spreadsheetId=sid).execute()["sheets"]
               if s["properties"]["title"] == tab)
    n = len(rows)
    widths = [45, 60, 230, 230, 160, 260, 260, 200, 85, 230, 260, 55, 150, 150]
    reqs = [{"setDataValidation": {"range": {"sheetId": gid, "startRowIndex": 1, "endRowIndex": n,
                                             "startColumnIndex": 11, "endColumnIndex": 12},
                                   "rule": {"condition": {"type": "BOOLEAN"}}}},
            {"repeatCell": {"range": {"sheetId": gid, "startRowIndex": 0, "endRowIndex": 1},
                            "cell": {"userEnteredFormat": {"textFormat": {"bold": True}}},
                            "fields": "userEnteredFormat.textFormat"}},
            {"repeatCell": {"range": {"sheetId": gid, "startRowIndex": 1, "endRowIndex": n},
                            "cell": {"userEnteredFormat": {"wrapStrategy": "WRAP", "verticalAlignment": "TOP"}},
                            "fields": "userEnteredFormat(wrapStrategy,verticalAlignment)"}}]
    reqs += [{"updateDimensionProperties": {"range": {"sheetId": gid, "dimension": "COLUMNS", "startIndex": i,
                                                      "endIndex": i + 1},
                                            "properties": {"pixelSize": w}, "fields": "pixelSize"}}
             for i, w in enumerate(widths)]
    svc.batchUpdate(spreadsheetId=sid, body={"requests": reqs}).execute()


def plan_rows(values: list[list[str]]) -> list[tuple[int, dict]]:
    """(sheet row number, record) for every pair row, after safety checks on the whole tab."""
    recs = records(values)
    if not recs or list(recs[0])[:len(SEND_HEADERS)] != SEND_HEADERS:
        raise ValueError("the to-send tab does not have the expected columns")
    out, seen = [], []
    for i, r in enumerate(recs, start=2):
        es = [norm(r[k]) for k in PEOPLE_COLUMNS if norm(r[k])]
        if not es:
            continue
        if len(es) < 2 or any("@" not in e for e in es):
            raise ValueError(f"row {i} does not hold two addresses")
        seen += es
        out.append((i, {**r, "emails": es}))
    if len(seen) != len(set(seen)):
        raise ValueError("an address appears in two rows of the to-send tab")
    if sum(len(r["emails"]) for _, r in out) > MAX_EMAILS * 3:
        raise ValueError("too many rows")
    return out


def is_ticked(value) -> bool:
    return str(value).strip().upper() == "TRUE"


def to_send(rows: list[tuple[int, dict]]) -> list[tuple[int, dict]]:
    """The ticked rows that have no "Sent at"."""
    return [(n, r) for n, r in rows if is_ticked(r.get("Send")) and not (r.get("Sent at") or "").strip()]


def draft_id_of(r: dict) -> str:
    return (r.get(DRAFT_HEADER) or "").strip()


def raw_of(msg: MIMEText) -> str:
    return base64.urlsafe_b64encode(msg.as_bytes()).decode()


def set_cell(svc, sid: str, tab: str, column: str, row: int, value: str) -> None:
    svc.values().update(spreadsheetId=sid, range=f"'{tab}'!{column}{row}", valueInputOption="RAW",
                        body={"values": [[value]]}).execute()


def label_id(g, name: str) -> str:
    """Id of the Gmail label `name`, created when missing."""
    for lab in g.users().labels().list(userId="me").execute().get("labels", []):
        if lab["name"] == name:
            return lab["id"]
    return g.users().labels().create(userId="me", body={
        "name": name, "labelListVisibility": "labelShow", "messageListVisibility": "show"}).execute()["id"]


def labelled_drafts(g, lab: str) -> list[str]:
    """Ids of every draft that carries the label."""
    out, page = [], None
    while True:
        res = g.users().drafts().list(userId="me", maxResults=500, pageToken=page).execute()
        for d in res.get("drafts", []):
            m = g.users().messages().get(userId="me", id=d["message"]["id"], format="minimal").execute()
            if lab in m.get("labelIds", []):
                out.append(d["id"])
        page = res.get("nextPageToken")
        if not page:
            return out


def draft_recipients(g, draft_id: str) -> list[str] | None:
    """Every address on the draft (To, Cc, Bcc), or None when the draft is no longer in Gmail."""
    from googleapiclient.errors import HttpError
    try:
        d = g.users().drafts().get(userId="me", id=draft_id, format="metadata").execute()
    except HttpError as e:
        if e.resp.status == 404:
            return None
        raise
    heads = {}
    for h in d["message"].get("payload", {}).get("headers", []):
        heads.setdefault(h["name"].lower(), []).append(h["value"])
    return sorted({a.lower() for k in ("to", "cc", "bcc") for v in heads.get(k, []) for a in ADDRESS.findall(v)})


def draft(round_name: str, tab: str, force: bool = False) -> dict:
    """One Gmail draft per ticked, unsent row that has none yet (with --force, the row's old draft is replaced).
    The draft id goes in the row right after the draft exists, so a re-run never makes a second one."""
    from googleapiclient.errors import HttpError
    svc, sid = sheets(), sheet_id()
    rows = plan_rows(read_tab(svc, sid, tab))
    todo = [(n, r) for n, r in to_send(rows) if force or not draft_id_of(r)]
    if len(todo) > MAX_EMAILS:
        raise SystemExit(f"{len(todo)} drafts to make is above the {MAX_EMAILS} safety cap")
    (subject, body), source = intro_template(round_name)
    g = gmail()
    lab = label_id(g, draft_label(round_name))
    made = replaced = 0
    for n, r in todo:
        old = draft_id_of(r)
        if old:
            try:
                g.users().drafts().delete(userId="me", id=old).execute()
                replaced += 1
            except HttpError as e:
                if e.resp.status != 404:
                    raise
        msg = build_message(subject, body_for(body, len(r["emails"])), r["emails"], round_name)
        d = g.users().drafts().create(userId="me", body={"message": {"raw": raw_of(msg)}}).execute()
        set_cell(svc, sid, tab, "N", n, d["id"])
        g.users().messages().modify(userId="me", id=d["message"]["id"], body={"addLabelIds": [lab]}).execute()
        made += 1
        time.sleep(0.3)
    in_gmail = set(labelled_drafts(g, lab))
    in_sheet = {draft_id_of(r) for _, r in plan_rows(read_tab(svc, sid, tab)) if draft_id_of(r)}
    return {"made": made, "replaced": replaced, "source": source, "label": draft_label(round_name),
            "drafts_in_gmail": len(in_gmail), "rows_with_draft": len(in_sheet),
            "not_in_sheet": len(in_gmail - in_sheet), "missing_in_gmail": len(in_sheet - in_gmail),
            "held": sum(1 for _, r in rows if not is_ticked(r.get("Send")))}


def send(round_name: str, tab: str, now_ok: bool, dry_run: bool = False) -> dict:
    if not now_ok:
        wait = seconds_to_wait(round_name, datetime.now(timezone.utc))
        if wait is None:
            print("not time to send")
            return {"skipped": True}
        if wait and not dry_run:
            print(f"waiting {int(wait)} s for the send time")
            time.sleep(wait)
    svc, sid = sheets(), sheet_id()
    if not tab_exists(svc, sid, tab):
        print(f"'{tab}' is missing: matching first")
        match(round_name, tab)
    rows = plan_rows(read_tab(svc, sid, tab))
    todo = to_send(rows)
    if len(todo) > MAX_EMAILS:
        raise SystemExit(f"{len(todo)} emails to send is above the {MAX_EMAILS} safety cap")
    out_now = not_paired(svc, sid)
    (subject, body), source = intro_template(round_name)
    g = gmail()
    sent, failed = 0, []
    skipped = {"blocked": [], "gone": [], "changed": []}
    for n, r in todo:
        did = draft_id_of(r)
        what = send_decision(r["emails"], draft_recipients(g, did) if did else None, bool(did), out_now)
        if what != "send":
            skipped[what].append(n)
            continue
        if dry_run:
            sent += 1
            continue
        try:
            if did:
                g.users().drafts().send(userId="me", body={"id": did}).execute()
            else:
                msg = build_message(subject, body_for(body, len(r["emails"])), r["emails"], round_name)
                g.users().messages().send(userId="me", body={"raw": raw_of(msg)}).execute()
        except Exception as e:  # noqa: BLE001
            failed.append(n)
            print(f"[error] row {n}: {type(e).__name__}")
            continue
        set_cell(svc, sid, tab, "M", n, datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
        sent += 1
        time.sleep(1.5)
    held = sum(1 for _, r in rows if not is_ticked(r.get("Send")))
    already = sum(1 for _, r in rows if (r.get("Sent at") or "").strip())
    return {"sent": sent, "failed": len(failed), "failed_rows": failed, "held": held, "already": already,
            "source": source, "pairs": len(rows), "dry_run": dry_run,
            **{k: len(v) for k, v in skipped.items()}, **{f"{k}_rows": v for k, v in skipped.items()}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["match", "draft", "send", "test"])
    ap.add_argument("--round", required=True, choices=[*ROUNDS, "due"],
                    help='a round of ROUNDS; "due" (send only) = the round whose send window is open now')
    ap.add_argument("--force", action="store_true",
                    help="match: rebuild the to-send tab even if it exists; draft: replace the unsent rows' drafts")
    ap.add_argument("--now", action="store_true", help="send: do not wait for the scheduled time")
    ap.add_argument("--dry-run", action="store_true", help="send: decide every row and send nothing")
    ap.add_argument("--to", help="test: the one address that gets the sample email")
    a = ap.parse_args()
    if a.round == "due":
        if a.step != "send":
            raise SystemExit('--round due only goes with "send"')
        a.round = due_round(datetime.now(timezone.utc))
        if not a.round:
            print("no round is due: nothing to send")
            return 0
    link = f"https://docs.google.com/spreadsheets/d/{sheet_id()}/edit"
    tab = f"{a.round} (to send)"
    at = ROUNDS[a.round]["send_at"]
    day = f"{at:%b} {at.day}"
    if a.step == "test":
        if not a.to or not is_test(a.to):
            raise SystemExit("test needs --to with one of your own test addresses")
        res = match(a.round, f"{a.round} (preview)", force=True)
        print("preview:", json.dumps(res))
        (subject, body), source = intro_template(a.round)
        msg = build_message("[TEST] " + subject, body, [a.to], a.round)
        gmail().users().messages().send(userId="me", body={"raw": raw_of(msg)}).execute()
        print(f"sample email sent to the test address (template from {source})")
        return 0
    if a.step == "match":
        res = match(a.round, tab, force=a.force)
        print("match:", json.dumps(res))
        if not res.get("skipped"):
            notify(f"Accountability pairs for {a.round} are ready ({res['pairs']} pairs)",
                   f"{res['people']} people opted in: {res['kept']} reviewed pairs kept, {res['new']} new pairs "
                   f"(matched by {res['method']}), {res['trios']} group(s) of three, {res['invalid']} invalid "
                   f"address(es) left out.\n\n{res['held']} pair(s) are on hold (Send unticked) because someone may "
                   f"be under 18: tick Send to include them.\n\nThe intros go out automatically on {day} at "
                   f"{at:%H:%M} UTC. To hold a pair, untick Send on its row in the tab '{tab}':\n{link}\n")
        return 0
    if a.step == "draft":
        if not ROUNDS[a.round]["drafts"]:
            raise SystemExit(f"the {a.round} round does not use Gmail drafts")
        res = draft(a.round, tab, force=a.force)
        print("draft:", json.dumps(res))
        return 1 if res["not_in_sheet"] or res["missing_in_gmail"] else 0
    res = send(a.round, tab, a.now, dry_run=a.dry_run)
    print("send:", json.dumps({k: v for k, v in res.items() if not k.endswith("_rows")}))
    not_sent = 0 if res.get("skipped") else res["blocked"] + res["gone"] + res["changed"]
    if not res.get("skipped") and not a.dry_run and (res["sent"] or res["failed"] or not_sent):
        notify(f"Accountability intros for {a.round}: {res['sent']} sent"
               + (f", {res['failed']} FAILED" if res["failed"] else "")
               + (f", {not_sent} not sent" if not_sent else ""),
               f"Sent {res['sent']} intro emails from igor@clearerthinking.org (text from {res['source']}, or the "
               f"Gmail draft where a pair had one).\n"
               f"Failed: {res['failed']} (rows {res['failed_rows']}); a later run retries them.\n"
               f"Not sent, on purpose:\n"
               f"  {res['blocked']} with someone who is on the 'Not paired' tab (rows {res['blocked_rows']}); their "
               f"partner got no intro this month\n"
               f"  {res['gone']} whose draft was no longer in Gmail, deleted or sent by hand (rows {res['gone_rows']})\n"
               f"  {res['changed']} whose draft no longer goes to the pair in the sheet (rows {res['changed_rows']})\n"
               f"Held (Send unticked): {res['held']}. Sent in an earlier run: {res['already']}.\n\n{link}\n")
    return 1 if res.get("failed") else 0


if __name__ == "__main__":
    sys.exit(main())
