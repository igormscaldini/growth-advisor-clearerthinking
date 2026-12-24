"""The Google Ads agent: manages Clearer Thinking's campaigns and emails Igor everything it changed.

    .venv/bin/python ads_agent.py                 # what is due today (daily watch; weekly cycle on Mondays)
    .venv/bin/python ads_agent.py --weekly        # force the weekly cycle
    .venv/bin/python ads_agent.py --weekly --creative   # ...with the monthly asset step
    .venv/bin/python ads_agent.py --undo 12       # reverse change number 12 of the ledger
    .venv/bin/python ads_agent.py --status

Without ADS_AGENT_LIVE=1 (or --live) every run is a DRY RUN: it reads, decides, has Google validate
each change without applying it, and reports what it would have done.

The goal it works toward (Igor, 2026-12-22): newsletter subscribers who open the emails. So a campaign
is judged on the people it added to the beehiiv list and whether they open (ads_cohorts.py), never on
Google's own conversion count.

Its mandate (Igor, 2026-12-24): "apply all the suggestions necessary, without my approval", under two
hard rules: never more than $50 a day, and every change emailed to him with its reason. So nothing
here waits for a yes. The report keeps one list for what only he can do (a campaign nobody listed,
a beehiiv setting), and a change stays marked unreported until an email that names it went out.

Rhythm, and why:
- DAILY, a watch, not an optimisation: keep the account inside the daily cap; pause a campaign that
  keeps spending while sign-ups have stopped; complete a campaign's tracking tag and take the change
  back if sign-ups stop arriving under it; apply the country list of a campaign it meets for the
  first time. Emails only when it acted or found something.
- WEEKLY (Mondays), the optimisation cycle: quality reading per campaign and per country, countries
  cut back, dropped or put on test, budget moved toward who opens, brand and irrelevant search terms
  blocked, unsuitable placements excluded. Always emails. Weekly because Google asks for two weeks
  before judging a change and search-term and conversion data lag by days; a daily optimiser would
  be reacting to noise.
- MONTHLY (first weekly cycle in 28 days): the weakest asset of each kind is paused and new
  headlines or descriptions are written into free places, on numbers from the current set-up only.

Who decides what: arithmetic lives in ads_rules.py, the limits in ads_actions.py, and the model is asked
only about language (is this search a mismatch, is this placement unsuitable, write a headline, sum the
week up). The model has no tools and never touches the account: it returns proposals, and every one
goes through ads_actions.validate.

Public logs: on GitHub Actions this prints counts only, never search terms, names or report text.
"""
from __future__ import annotations

import argparse
import html as html_lib
import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).parent
load_dotenv(ROOT / ".env")

import ads_actions as A  # noqa: E402
import ads_cohorts  # noqa: E402
import ads_config  # noqa: E402
import ads_rules as R  # noqa: E402

ON_CI = os.environ.get("GITHUB_ACTIONS") == "true"
RUNS_KEPT = 200
WEEKLY_WEEKDAY = 0   # Monday
VOICE_FILE = ROOT / ".claude" / "skills" / "ct-writer" / "references" / "voice.md"


def say(text: str) -> None:
    print(f"[ads-agent] {text}", file=sys.stderr, flush=True)


def report_to() -> str:
    import email_transport

    return os.getenv("ADS_AGENT_REPORT_TO") or os.getenv("ADVISOR_EMAIL_TO") or email_transport.EMAIL_FROM


def account_today() -> date:
    return datetime.now(timezone.utc).astimezone(ads_cohorts.ACCOUNT_TZ).date()


# ---------- the ledger file: changes and run stamps ----------

def load_book() -> dict:
    """{"changes": [...], "runs": [...]}; an older file that is a bare list of changes is accepted."""
    data = A.load_ledger() if A.LEDGER_FILE.exists() else []
    if isinstance(data, list):
        return {"changes": data, "runs": []}
    return {"changes": data.get("changes", []), "runs": data.get("runs", [])}


def save_book(book: dict, message: str) -> str | None:
    """Encrypt, commit and push the ledger. Returns an error string or None."""
    import advisor_memory

    book["runs"] = book["runs"][-RUNS_KEPT:]
    A.save_ledger(book)
    return advisor_memory.git_commit_and_push([A.LEDGER_FILE], message)


def last_run(book: dict, mode: str) -> date | None:
    """The last day a cycle of this kind ran and reported, live or as a dry run: the rhythm is the
    same in report-only mode."""
    stamps = [r["day"] for r in book["runs"] if r["mode"] == mode]
    return date.fromisoformat(max(stamps)) if stamps else None


def due_modes(book: dict, today: date) -> dict:
    """Which cycles are due: weekly on Mondays (or when the last one is over a week old, since GitHub
    sometimes skips a scheduled run), the creative step with the first weekly cycle in 28 days. The
    job is scheduled twice a day; the second run of a Monday finds the cycle done and only watches."""
    last_weekly, last_creative = last_run(book, "weekly"), last_run(book, "creative")
    weekly = today.weekday() == WEEKLY_WEEKDAY or (last_weekly is not None and (today - last_weekly).days > 7)
    if last_weekly == today:
        weekly = False
    creative = weekly and (last_creative is None or (today - last_creative).days >= 28)
    return {"weekly": weekly, "creative": creative}


# ---------- reading the account ----------

def read_account(today: date, weekly: bool, ledger: list = ()) -> dict:
    """Everything the run needs from Google Ads, per managed campaign. The ledger says when each
    campaign's current set-up began: asset numbers from before it describe another audience."""
    import ads_data

    ctx = {"today": today, "campaigns": {}, "all_campaigns": ads_data.campaigns(), "errors": []}
    listed = {c["id"]: c for c in ctx["all_campaigns"]}
    since = today - timedelta(days=45)
    month_ago = today - timedelta(days=30)
    yesterday = today - timedelta(days=1)
    for cid, cfg in ads_config.CAMPAIGNS.items():
        if cid not in listed:
            ctx["errors"].append(f"Campaign {cid} ({cfg['name']}) is in ads_config.py but not in the account.")
            continue
        c = dict(listed[cid])
        c["cfg"] = cfg
        c["regime"] = R.regime_start(cfg, list(ledger), cid)
        c["daily"] = ads_data.daily(cid, since, yesterday)
        c["emails"] = ads_data.email_conversions_by_day(cid, since, yesterday)
        c["criteria"] = ads_data.criteria(cid)
        c["asset_groups"] = ads_data.asset_groups(cid)
        if weekly:
            week_ago = today - timedelta(days=7)
            c["networks"] = ads_data.split(cid, week_ago, yesterday, "ad_network_type")
            c["countries"] = ads_data.by_country(cid, week_ago, yesterday)
            c["search_terms"] = ads_data.search_terms(cid, month_ago, yesterday)
            c["placements"] = ads_data.placements(cid, month_ago, yesterday)
            c["assets_since"] = max(month_ago, c["regime"] or month_ago)
            c["assets"] = ads_data.assets(cid, c["assets_since"], max(yesterday, c["assets_since"]))
            c["tag_fill"] = ads_data.tag_fill(cid, week_ago, yesterday)
        ctx["campaigns"][cid] = c
    ctx["exclusions"] = ads_data.account_exclusions() if weekly else []
    ctx["changes"] = ads_data.change_events(today - timedelta(days=7 if weekly else 1), today)
    names = set()
    for c in ctx["campaigns"].values():
        names.update(c["criteria"]["locations"])
        names.update(c["cfg"].get("countries") or [])
        names.update(c["cfg"].get("candidate_countries") or [])
        names.update(x["id"] for x in c.get("countries", []))
    ctx["country_names"] = ads_data.geo_names(names) if names else {}
    return ctx


def validation_state(ctx: dict) -> dict:
    """The account in the shape ads_actions.validate reads."""
    return {
        "campaigns": {c["id"]: {"status": c["status"], "budget": c["budget"], "budget_id": c["budget_id"],
                                "budget_shared": c["budget_shared"], "name": c["name"]}
                      for c in ctx["all_campaigns"]},
        "negatives": {cid: list(c["criteria"]["negative_keywords"]) for cid, c in ctx["campaigns"].items()},
        "search_terms": {cid: c.get("search_terms", []) for cid, c in ctx["campaigns"].items()},
        "exclusions": list(ctx["exclusions"]),
        "assets": {cid: c.get("assets", []) for cid, c in ctx["campaigns"].items()},
        "locations": {cid: list(c["criteria"]["location_targets"]) for cid, c in ctx["campaigns"].items()},
        "asset_groups": {cid: list(c.get("asset_groups") or []) for cid, c in ctx["campaigns"].items()},
    }


def read_subscribers(today: date, days: int | None = None) -> list:
    """Slimmed beehiiv records created in the last `days` days (default: since the earliest day any
    reading needs)."""
    import beehiiv_walk

    first = today - timedelta(days=days or (R.EVAL_DAYS + R.MATURITY_DAYS + 2))
    start = int(datetime(first.year, first.month, first.day, tzinfo=timezone.utc).timestamp())
    started = time.time()
    rows = beehiiv_walk.walk_created_between(start, int(time.time()), segment_seconds=6 * 3600)
    say(f"beehiiv: {len(rows):,} records since {first} in {time.time() - started:.0f}s")
    return rows


# ---------- the numbers of the report ----------

def week_numbers(c: dict, rows: list, today: date, back: int = 0) -> dict:
    """Spend, Google's sign-up count and the real new subscribers of a 7-day window that ended
    `back` weeks ago."""
    end = today - timedelta(days=1 + 7 * back)
    start = end - timedelta(days=6)
    days = [start + timedelta(days=i) for i in range(7)]
    tag = c["cfg"]["tag"]
    new = [r for r in rows if r.get("created") is not None and start <= ads_cohorts.signup_day(r) <= end
           and ads_cohorts.first_campaign_tag(r) == tag and ads_cohorts.rules.is_subscriber(r)]
    cost = sum(c["daily"].get(d, {}).get("cost", 0) for d in days)
    return {"start": start, "end": end, "cost": cost,
            "clicks": sum(c["daily"].get(d, {}).get("clicks", 0) for d in days),
            "impressions": sum(c["daily"].get(d, {}).get("impressions", 0) for d in days),
            "ads_signups": sum(c["emails"].get(d, 0) for d in days),
            "new_subscribers": len(new),
            "cost_per_new": (cost / len(new)) if new else None}


def quality_reading(c: dict, rows: list, today: date) -> dict | None:
    regime = c.get("regime") or R.regime_start(c["cfg"], [], c["id"])
    window = R.eval_window(today, regime)
    if not window:
        return None
    spend = {d: m["cost"] for d, m in c["daily"].items()}
    reading = ads_cohorts.evaluate(rows, c["cfg"]["tag"], spend, *window)
    reading["simple_check"] = ads_cohorts.simple_check(rows, c["cfg"]["tag"], *window)
    return reading


def read_countries(c: dict, rows: list, reading: dict | None) -> dict | None:
    """The same reading country by country, from the place Google writes into each subscriber's tag,
    with each country's spend over the same days. None while no tag of the window names a place."""
    import ads_data

    if not reading:
        return None
    start, end = date.fromisoformat(reading["start"]), date.fromisoformat(reading["end"])
    tag = c["cfg"]["tag"]
    places = {ads_cohorts.first_tag_parts(r)["geo"] for r in rows if ads_cohorts.first_campaign_tag(r) == tag}
    places.discard(None)
    if not places:
        return None
    spend = {x["id"]: x["cost"] for x in ads_data.by_country(c["id"], start, end)}
    out = ads_cohorts.country_readings(rows, tag, start, end, ads_data.countries_of(places), spend)
    out["names"] = ads_data.geo_names(out["countries"].keys())
    return out


def tag_watch(c: dict, ledger: list, today: date) -> dict | None:
    """During the ten days after a tag change: the change that takes it back, when sign-ups stopped
    reaching the list under the campaign's tag. Reads beehiiv only while such a change is that young."""
    young = [e for g in c.get("asset_groups") or [] for e in A.tracking_changes(ledger, g["id"])[-1:]
             if e["params"].get("rule") != A.TAG_REVERT
             and R.TAG_WATCH_FROM <= (today - A._when(e)).days <= R.TAG_WATCH_TO]
    if not young:
        return None
    tagged = {}
    for r in read_subscribers(today, days=R.TAG_WATCH_TO + 2):
        if (r.get("created") is not None and ads_cohorts.first_campaign_tag(r) == c["cfg"]["tag"]
                and ads_cohorts.rules.is_subscriber(r)):
            day = ads_cohorts.signup_day(r)
            tagged[day] = tagged.get(day, 0) + 1
    return next((fix for fix in (R.tag_broken(e, c["emails"], tagged, today) for e in young) if fix), None)


# ---------- the model's part: language only ----------

def _ask_json(system: str, user: str) -> list:
    import advisor_memory

    return advisor_memory.parse_json_array(advisor_memory.claude_text(system, user))


SEARCH_SYSTEM = """You are reviewing the search terms of a Google Ads Performance Max campaign for Clearer \
Thinking, a non-profit-style project that publishes free interactive tools and a newsletter about reasoning, \
psychology and decision making.

What the campaign advertises: {theme}

What it is for: adults who have never heard of Clearer Thinking, who sign up for the newsletter after the \
test and then actually read it.

Your task in this step is narrow. Point out searches that are plainly a mismatch: the person was looking \
for something this page cannot give them (a hiring or school exam they must pass, a medical or psychiatric \
diagnosis, a game, homework answers, another company's product by name, content for children). Money spent \
there buys nobody who will read a newsletter.

Leave almost everything else alone. A broad or loosely related search that brings sign-ups is doing its \
job, and Google's bidding already steers away from searches that do not convert. A negative keyword is \
blunt and stays in place for months, so propose one only when you could defend it to the account owner as \
obviously right. Returning an empty list is a normal, good answer.

For each proposal give the shortest wording that captures the mismatch without catching good searches. \
Use "PHRASE" when any search containing those words in that order should be blocked, "EXACT" when only \
that one search is the problem. The wording must be made of words that appear in the listed searches.

Reply with a JSON array and nothing else: [{{"text": "...", "match_type": "PHRASE" or "EXACT", \
"reason": "one plain sentence for the account owner"}}]"""

PLACEMENT_SYSTEM = """You are looking at where a Google Ads Performance Max campaign for Clearer Thinking \
was shown (videos, sites and apps) over the last 30 days. Clearer Thinking publishes free interactive tools \
and an English-language newsletter about reasoning, psychology and decision making, for adults.

What the campaign advertises: {theme}

Two things are asked of you.

1. "observation": one or two plain sentences telling the account owner who seems to be seeing these ads, \
judging from the list as a whole (for example the country, age group or interest the placements point to). \
Say only what the list supports. If the list shows no pattern, say so.

2. "exclude": placements from the list marked CAN EXCLUDE whose audience is plainly wrong for this campaign: \
content made for children or school pupils, mobile games, content in a language other than English, or \
content a careful brand would not appear beside. General education for adults, science, news, \
self-improvement and ordinary entertainment are fine and should be left alone. An empty list is a normal \
answer, and it is the right one when in doubt.

Reply with a JSON array holding one object and nothing else: \
[{{"observation": "...", "exclude": [{{"placement": "<the id exactly as listed>", "reason": "one plain sentence"}}]}}]"""

TEXT_SYSTEM = """You write ad text for a Google Ads Performance Max campaign for Clearer Thinking. Nobody \
reviews this text before it runs, so it must be something the team would sign without a second look: \
accurate, plain, and in the house voice described below.

What the campaign advertises: {theme}

Facts you may use, and the only ones: the test is free; it takes about 8 minutes; it is online; at the end \
the person gets a report about how they reason. Do not state anything else as fact (no numbers of people, \
no named studies, no claims about results or accuracy), and do not promise an outcome.

Each line must work alone, because Google combines headlines and descriptions freely. Say what the thing \
is and what the person gets. No exclamation marks, no words in capitals, no hype, no questions that could \
sit on any brand's page.

The house voice (the full reference the team writes from):
{voice}

You will be given the text assets that are live now with their numbers, and the places that are free. \
Write candidates only for the free places, and only if you have something that is not a rewording of a \
live line. Stay inside the character limit of each kind.

Reply with a JSON array and nothing else: \
[{{"field_type": "HEADLINE" | "LONG_HEADLINE" | "DESCRIPTION", "text": "...", \
"reason": "one plain sentence on what this line adds"}}]"""

SUMMARY_SYSTEM = """You write the opening paragraph of a report that an automated Google Ads agent emails to \
Igor, who runs growth at Clearer Thinking. His goal for the ads: newsletter subscribers who open the emails.

The agent acts without asking him: nothing in the facts is waiting for his approval.

You get the facts of this run. Write 3 to 6 plain sentences: what the agent changed and why (or that it \
changed nothing and why that is right), what the numbers say about what the ads are buying (cost per new \
subscriber, whether those subscribers open, cost per reader), and, if the facts list something only he can \
do, that one thing. Lead with what matters most to him.

Use only numbers that appear in the facts, exactly as given. Do not add advice the facts do not support. \
Write full sentences a busy reader can take in once. No greeting, no sign-off, no headings, no lists, no \
em dashes."""


def judge_search_terms(c: dict) -> tuple:
    """(proposed negative-keyword actions, note). The model sees the costliest unblocked searches."""
    todo = R.search_terms_to_judge(c["search_terms"], c["criteria"]["negative_keywords"])
    if not todo:
        return [], "No search term cost enough to review."
    total_cost = sum(t["cost"] for t in c["search_terms"]) or 1
    total_conv = sum(t["conversions"] for t in c["search_terms"])
    lines = [f"{t['term']} | ${t['cost']:.2f} | {t['clicks']} clicks | {t['conversions']:.0f} sign-ups" for t in todo]
    user = (f"All search terms of the last 30 days together: ${total_cost:.0f}, {total_conv:.0f} sign-ups "
            f"(${total_cost / total_conv if total_conv else 0:.2f} each).\n\n"
            "search | cost | clicks | sign-ups counted by Google\n" + "\n".join(lines))
    proposals = _ask_json(SEARCH_SYSTEM.format(theme=c["cfg"]["theme"]), user)
    known = [t["term"] for t in todo]
    actions = []
    for p in proposals:
        text = " ".join(str(p.get("text") or "").lower().split())
        hits = [t for t in todo if A.blocks(text, "PHRASE", t["term"])]
        if not text or not hits or not any(A.blocks(text, "PHRASE", k) for k in known):
            continue  # wording that is not in the list it was shown
        actions.append({"type": A.NEGATIVE,
                        "params": {"campaign_id": c["id"], "text": text,
                                   "match_type": str(p.get("match_type") or "").upper()},
                        "reason": _clean(str(p.get("reason") or "A search this page cannot answer.")),
                        "evidence": (f"{len(hits)} reviewed search term(s) containing it cost "
                                     f"${sum(t['cost'] for t in hits):.2f} and brought "
                                     f"{sum(t['conversions'] for t in hits):.0f} sign-ups in the last 30 days.")})
    return actions, f"Reviewed the {len(todo)} costliest search terms that are not blocked yet."


def judge_placements(c: dict, exclusions: list) -> tuple:
    """(proposed exclusions, the model's sentence about who sees the ads, concentration)."""
    shown = sum(p["impressions"] for p in c["placements"])
    off_google = sum(p["impressions"] for p in c["placements"] if p["type"] != "GOOGLE_PRODUCTS")
    concentration = R.placement_concentration(c["placements"], shown)
    can = {p["placement"]: p for p in R.placements_to_judge(c["placements"], exclusions, shown)}
    listed = [p for p in c["placements"] if p["type"] != "GOOGLE_PRODUCTS"][:60]
    if not listed:
        return [], "", concentration
    lines = [f"{p['placement']} | {p['type']} | {p['name'][:90]} | {p['impressions']:,} impressions"
             f"{' | CAN EXCLUDE' if p['placement'] in can else ''}" for p in listed]
    user = (f"The {len(listed)} most shown placements outside Google's own surfaces "
            f"({off_google:,} impressions on such placements in the list of {shown:,}):\n\n"
            "id | kind | name | impressions\n" + "\n".join(lines))
    reply = _ask_json(PLACEMENT_SYSTEM.format(theme=c["cfg"]["theme"]), user)
    answer = reply[0] if reply and isinstance(reply[0], dict) else {}
    actions = []
    for item in answer.get("exclude") or []:
        p = can.get(str(item.get("placement") or ""))
        action = R.placement_action(p, _clean(str(item.get("reason") or "Unsuitable placement."))) if p else None
        if action:
            actions.append(action)
    return actions, _clean(str(answer.get("observation") or "")), concentration


def write_text_assets(c: dict) -> list:
    slots = R.text_slots(c["assets"])
    if not slots:
        return []
    live = [a for a in c["assets"] if a["status"] == "ENABLED" and a["field_type"] in A.TEXT_MAX_CHARS]
    lines = [f"{a['field_type']} | {a['text']} | {a['impressions']:,} impressions | {a['conversions']:.0f} sign-ups"
             for a in sorted(live, key=lambda a: (a["field_type"], -a["impressions"]))]
    free = [f"{field_type}: {n} free, up to {A.TEXT_MAX_CHARS[field_type]} characters (asset group {group_id})"
            for (group_id, field_type), n in slots.items()]
    voice = VOICE_FILE.read_text() if VOICE_FILE.exists() else ""
    proposals = _ask_json(TEXT_SYSTEM.format(theme=c["cfg"]["theme"], voice=voice),
                          "Live text assets, last 30 days:\n" + "\n".join(lines)
                          + "\n\nFree places:\n" + "\n".join(free)
                          + f"\n\nWrite at most {A.LIMITS['text_assets_per_30_days']} lines in total.")
    group_of = {field_type: group_id for (group_id, field_type) in slots}
    actions = []
    for p in proposals:
        field_type = str(p.get("field_type") or "").upper()
        if field_type not in group_of:
            continue
        actions.append({"type": A.TEXT_ASSET,
                        "params": {"campaign_id": c["id"], "asset_group_id": group_of[field_type],
                                   "field_type": field_type, "text": " ".join(str(p.get("text") or "").split())},
                        "reason": _clean(str(p.get("reason") or "A new angle for the campaign.")),
                        "evidence": f"{slots[(group_of[field_type], field_type)]} free place(s) of this kind."})
    return actions


def _clean(text: str) -> str:
    """No em dashes in anything Igor reads (his firmest rule), and one line."""
    text = re.sub(r"\s*[—―]\s*", ", ", text)
    text = re.sub(r"\s+–\s+", ", ", text)
    return " ".join(text.split())


def write_summary(facts: str, fallback: str) -> str:
    import advisor_memory

    try:
        text = advisor_memory.claude_text(SUMMARY_SYSTEM, facts)
        paragraphs = [_clean(p) for p in text.split("\n") if p.strip()]
        return "\n\n".join(paragraphs) or fallback
    except Exception as e:  # noqa: BLE001 - the report must go out without the model
        say(f"summary: model call failed ({type(e).__name__})")
        return fallback


# ---------- carrying the changes out ----------

def execute(actions: list, state: dict, book: dict, today: date, live: bool, run: str) -> dict:
    """Validate each proposed change, apply the ones that pass (for real only when `live`), and keep
    the account picture and the ledger in step so the limits hold inside one run too."""
    out = {"done": [], "rejected": [], "failed": []}
    ledger = book["changes"]
    for action in actions:
        ok, why = A.validate(action, state, ledger, today)
        if not ok:
            out["rejected"].append({"action": action, "why": why})
            continue
        result = A.apply(action, dry_run=not live)
        if not result["ok"]:
            out["failed"].append({"action": action, "why": result["error"]})
            continue
        entry = A.new_entry(ledger, action, result, run)
        entry["dry_run"] = not live
        entry["reported"] = False   # until an email that names it went out (cmd_run)
        ledger.append(entry)
        _reflect(state, action)
        out["done"].append(entry)
    if not live:   # a dry run leaves no trace in the ledger
        book["changes"] = [e for e in ledger if not e.get("dry_run")]
    return out


def _reflect(state: dict, action: dict) -> None:
    kind, p = action["type"], action["params"]
    if kind == A.NEGATIVE:
        state["negatives"].setdefault(p["campaign_id"], []).append({"text": p["text"], "match_type": p["match_type"]})
    elif kind == A.PLACEMENT:
        state["exclusions"].append({"type": p["kind"], "value": p["value"]})
    elif kind == A.BUDGET:
        state["campaigns"][p["campaign_id"]]["budget"] = p["new"]
    elif kind == A.PAUSE_CAMPAIGN:
        state["campaigns"][p["campaign_id"]]["status"] = "PAUSED"
    elif kind == A.PAUSE_ASSET:
        for a in state["assets"].get(p["campaign_id"], []):
            if (a["asset_group_id"], a["asset_id"], a["field_type"]) == (p["asset_group_id"], p["asset_id"], p["field_type"]):
                a["status"] = "PAUSED"
    elif kind == A.LOCATIONS:
        gone = {x["geo"] for x in p.get("remove") or []}
        kept = [x for x in state["locations"].get(p["campaign_id"], []) if x["geo"] not in gone]
        state["locations"][p["campaign_id"]] = kept + [{"geo": g, "resource_name": ""} for g in p.get("add") or []]
    elif kind == A.TRACKING:
        for g in state["asset_groups"].get(p["campaign_id"], []):
            if g["id"] == p["asset_group_id"]:
                g["final_urls"] = [p["new_url"]]
    elif kind == A.TEXT_ASSET:
        state["assets"].setdefault(p["campaign_id"], []).append({
            "asset_group_id": p["asset_group_id"], "asset_id": -1, "field_type": p["field_type"],
            "status": "ENABLED", "text": p["text"], "name": "", "impressions": 0, "conversions": 0.0})


# ---------- one run ----------

def run_cycle(today: date, weekly: bool, creative: bool, live: bool, book: dict) -> dict:
    """Read, decide, act. Returns everything the report needs."""
    ledger = book["changes"]
    ctx = read_account(today, weekly, ledger)
    state = validation_state(ctx)
    report = {"today": today, "weekly": weekly, "creative": creative, "live": live, "campaigns": [],
              "notes": list(ctx["errors"]), "decisions": [], "model_errors": [], "held": [],
              "creative_done": False}
    handled, creative_for = set(), set()
    cap = ads_config.TOTAL_DAILY_BUDGET_CAP

    # Daily watch, every run. The cap first: it is a hard rule.
    proposed, over = R.cap_guard(ctx["all_campaigns"], set(ctx["campaigns"]), cap)
    report["decisions"] += over
    for cid, c in ctx["campaigns"].items():
        if c["status"] != "ENABLED":
            continue
        stop = R.no_signups(cid, c["daily"], c["emails"], c["budget"], today)
        if stop:
            proposed.append(stop)
        report["notes"] += [f"{c['name']}: {n}" for n in R.pacing_notes(c["daily"], c["budget"], today)]
        said = list(c.get("primary_status_reasons") or []) + [
            r for g in c.get("asset_groups") or [] for r in g.get("primary_status_reasons") or []]
        quiet = R.serving_note(c["daily"], c["budget"], today, said, always=weekly)
        if quiet:
            report["notes"].append(f"{c['name']}: {quiet}")
        waiting = R.review_note(c.get("asset_groups") or [], ledger, today)
        if waiting:
            report["notes"].append(f"{c['name']}: {waiting}")
        move = R.locations_plan(cid, c["cfg"].get("countries"), c["criteria"]["location_targets"],
                                ctx["country_names"], ledger)
        if move:
            proposed.append(move)
        proposed += R.tracking_plan(cid, c["cfg"], c.get("asset_groups") or [], ledger, today)
        back = tag_watch(c, ledger, today)
        if back:
            proposed.append(back)
    unlisted = [c for c in ctx["all_campaigns"] if c["status"] == "ENABLED" and c["id"] not in ads_config.CAMPAIGNS]
    for c in unlisted:
        report["decisions"].append(
            f"{c['name']} is enabled (${c['budget']:.2f} a day) but not listed in ads_config.py, so I do not "
            "manage it. Add it there with its utm_campaign tag if I should.")

    rows = []
    if weekly:
        rows = read_subscribers(today)
        evals = {}
        for cid, c in ctx["campaigns"].items():
            card = {"id": cid, "name": c["name"], "status": c["status"], "budget": c["budget"],
                    "primary_status_reasons": c["primary_status_reasons"],
                    "week": week_numbers(c, rows, today), "previous_week": week_numbers(c, rows, today, back=1),
                    "reading": quality_reading(c, rows, today), "networks": c["networks"],
                    "countries": c["countries"][:6], "country_total": sum(x["cost"] for x in c["countries"]),
                    "targeted": [ctx["country_names"].get(i, str(i)) for i in c["criteria"]["locations"]],
                    "search_note": "", "observation": "", "concentration": None,
                    "limited": R.disapproved(c["assets"]), "by_country": None, "tag_fill": c.get("tag_fill"),
                    "regime": c.get("regime"), "tag_since": None,
                    "ad_strength": [g["ad_strength"] for g in c["asset_groups"]]}
            if card["reading"]:
                evals[cid] = card["reading"]
            completed = [A._when(e) for g in c.get("asset_groups") or [] for e in A.tracking_changes(ledger, g["id"])[-1:]
                         if e["params"].get("rule") != A.TAG_REVERT]
            card["tag_since"] = max(completed) if completed else None
            unfilled = R.tag_fill_note(c["name"], card["tag_fill"], (today - max(completed)).days if completed else None)
            if unfilled:
                report["notes"].append(unfilled)
            if c["status"] == "ENABLED":
                try:
                    card["by_country"] = read_countries(c, rows, card["reading"])
                except Exception as e:  # noqa: BLE001 - without it the campaign is still read as a whole
                    report["notes"].append(f"{c['name']}: the country-by-country reading failed ({type(e).__name__}).")
                names = {**ctx["country_names"], **((card["by_country"] or {}).get("names") or {})}
                targets = c["criteria"]["location_targets"]
                back = R.restrict_plan(cid, c["cfg"], targets, card["reading"], names, ledger)
                moves = [back] if back else R.country_plan(
                    cid, c["cfg"], targets, card["reading"], card["by_country"],
                    {x["id"]: x["cost"] for x in c["countries"]}, ledger, today, names,
                    tests_on=bool(ads_config.LEVERS.get("country_tests")))
                if any(m["params"]["rule"] != A.LOC_TEST for m in moves):
                    handled.add(cid)   # the failing reading is answered: no budget cut on top
                proposed += moves
            if c["status"] == "ENABLED":
                proposed += R.brand_negatives(cid, c["search_terms"], c["criteria"]["negative_keywords"])
                try:
                    found, card["search_note"] = judge_search_terms(c)
                    proposed += found
                except Exception as e:  # noqa: BLE001 - a failed model step skips that step only
                    report["model_errors"].append(f"search terms of {c['name']}: {type(e).__name__}")
                try:
                    found, card["observation"], card["concentration"] = judge_placements(c, ctx["exclusions"])
                    proposed += found
                except Exception as e:  # noqa: BLE001
                    report["model_errors"].append(f"placements of {c['name']}: {type(e).__name__}")
                failing = bool(card["reading"]) and card["reading"]["verdict"] == ads_cohorts.FAILING
                if creative and failing:
                    report["held"].append(
                        f"Creative changes on {c['name']} (pausing the weakest asset, writing new headlines): "
                        "held while its subscribers fail the quality floor. The only per-asset signal is Google's "
                        "sign-up count, and right now those sign-ups are people who do not open, so it would steer "
                        "the creative toward the wrong audience.")
                elif creative and c.get("regime") and (today - c["regime"]).days < R.CREATIVE_SETTLE_DAYS:
                    report["held"].append(
                        f"Creative changes on {c['name']}: held until the current set-up is "
                        f"{R.CREATIVE_SETTLE_DAYS} days old (it began {c['regime']}). Before that, each asset's "
                        "numbers are too few or still describe the audience the campaign reached before. The "
                        "step comes back with the next weekly cycle.")
                elif creative:
                    creative_for.add(cid)
                    since = c.get("assets_since")
                    proposed += R.weakest_assets(cid, c["assets"], f"since {since}" if since else "in 30 days")
            report["campaigns"].append(card)
        managed = {cid: {**state["campaigns"][cid], "name": c["name"],
                         "constrained": "BUDGET_CONSTRAINED" in (c.get("primary_status_reasons") or [])}
                   for cid, c in ctx["campaigns"].items()}
        cut = {a["params"]["campaign_id"] for a in proposed if a["type"] == A.BUDGET}   # the cap guard's
        moves, notes = R.budget_plan({k: v for k, v in evals.items() if k not in cut}, managed, cap, handled=handled,
                                     account_total=sum(x["budget"] for x in ctx["all_campaigns"] if x["status"] == "ENABLED"))
        proposed += moves
        report["notes"] += notes
        silent = ads_cohorts.unreached(rows, today - timedelta(days=R.UNREACHED_TO), today - timedelta(days=R.UNREACHED_FROM))
        if silent["people"] >= ads_cohorts.MIN_COHORT and silent["share"] >= R.UNREACHED_SHARE:
            report["notes"].append(
                f"{silent['unreached']:,} of the {silent['people']:,} people who joined the list from "
                f"{silent['start']} to {silent['end']} (ads or not) have not been sent a single email yet: no "
                "welcome email and no newsletter. Someone who hears nothing for weeks opens less when the "
                "first email does arrive, so this lowers what every sign-up is worth. It is a beehiiv "
                "setting, not something I can change.")

    report["outcome"] = execute(proposed, state, book, today, live, "weekly" if weekly else "daily")

    if weekly and creative:
        # After the pauses, so that a place freed this run can be filled in the same run.
        writing = []
        for cid, c in ctx["campaigns"].items():
            if cid not in creative_for:
                continue
            c["assets"] = state["assets"][cid]
            try:
                writing += write_text_assets(c)
            except Exception as e:  # noqa: BLE001
                report["model_errors"].append(f"new text for {c['name']}: {type(e).__name__}")
        more = execute(writing, state, book, today, live, "weekly")
        for key in report["outcome"]:
            report["outcome"][key] += more[key]
        report["creative_done"] = bool(creative_for)

    ledger_times = {e["when"][:10] for e in book["changes"]}
    report["other_changes"] = [e for e in ctx["changes"]
                               if e["client"] != "GOOGLE_ADS_API" or e["when"][:10] not in ledger_times]
    return report


# ---------- the email ----------

def _money(value, digits: int = 2) -> str:
    return "n/a" if value is None else f"${value:,.{digits}f}"


def _pct(value, digits: int = 0) -> str:
    return "n/a" if value is None else f"{100 * value:.{digits}f}%"


def reading_lines(reading: dict | None) -> list:
    """The quality reading of one campaign in plain sentences."""
    if not reading:
        return ["Too early for a quality reading: the current set-up is under two weeks old."]
    if reading["ad"]["subscribers"] == 0:
        return [f"No new subscriber carries this campaign's tag for sign-ups {reading['start']} to {reading['end']}."]
    ad, org = reading["ad"], reading["organic"]
    span = f"{reading['start']} to {reading['end']}"
    if reading["verdict"] == ads_cohorts.TOO_SMALL:
        return [f"Sign-ups {span}: {ad['subscribers']:,} new subscribers for {_money(reading['spend'], 0)} "
                f"({_money(reading['cost_per_new_subscriber'])} each), of whom {ad['reached']:,} have been sent an "
                f"email so far. Too few to judge whether they open: I wait for {ads_cohorts.MIN_COHORT}."]
    low, high = reading["ratio_interval"]
    verdict = {ads_cohorts.OK: "passes the quality floor",
               ads_cohorts.FAILING: "FAILS the quality floor",
               ads_cohorts.UNCERTAIN: "is too close to the floor to call"}[reading["verdict"]]
    check = reading.get("simple_check") or {}
    lines = [
        f"People who signed up {span}: {ad['subscribers']:,} new subscribers for {_money(reading['spend'], 0)}, "
        f"{_money(reading['cost_per_new_subscriber'])} each. {_pct(ad['invalid_share'], 1)} of the records were "
        f"invalid addresses. {ad['reached']:,} of them have been sent at least one email so far "
        f"({ad['emails_received']:,} emails in all), and the reading rests on those.",
        f"They opened {_pct(ad['open_rate'], 1)} of the emails they received. People who signed up on a tool "
        f"without an ad on the same days opened {_pct(reading['expected_open_rate'], 1)}. So ad subscribers "
        f"open at {_pct(reading['quality_ratio'])} of the organic rate (95% range {_pct(low)} to {_pct(high)}), "
        f"which {verdict} of {_pct(ads_cohorts.QUALITY_FLOOR)}.",
        f"Cost per reader (one more expected open per edition): {_money(reading['cost_per_reader'])}.",
    ]
    if check.get("ad_opened_any") is not None and check.get("organic_opened_any") is not None:
        lines.append(f"Independent check: {_pct(check['ad_opened_any'])} of ad subscribers opened at least one "
                     f"email, against {_pct(check['organic_opened_any'])} of organic sign-ups.")
    return lines


COUNTRY_LINE_MIN = 10   # subscribers in the window before a country gets its own line


def country_lines(card: dict) -> list:
    """The reading country by country, or why there is none yet."""
    fill, found = card.get("tag_fill"), card.get("by_country")
    lines = []
    if fill and fill["clicks"]:
        since = card.get("tag_since")
        young = f" The tag was completed on {since}, so clicks before that day count as unfilled." if since else ""
        lines.append(f"Tag check: Google wrote the place of the click into the tag for "
                     f"{_pct(fill['with_place'] / fill['clicks'])} of the last 7 days' {fill['clicks']:,} clicks.{young}")
    if not found or not found["tagged"]:
        return lines
    names = found.get("names") or {}
    span = f"{card['reading']['start']} to {card['reading']['end']}"
    if found["coverage"] < R.COUNTRY_MIN_COVERAGE:
        return lines + [f"Country by country: {_pct(found['coverage'])} of the subscribers who signed up {span} carry "
                        f"a tag that names the place of the click. I judge countries once it is "
                        f"{_pct(R.COUNTRY_MIN_COVERAGE)} (the tag changed partway through that window)."]
    words = {ads_cohorts.OK: "passes", ads_cohorts.FAILING: "FAILS", ads_cohorts.UNCERTAIN: "too close to call",
             ads_cohorts.TOO_SMALL: "too few to judge"}
    rows = sorted(found["countries"].items(), key=lambda kv: -kv[1]["ad"]["subscribers"])
    shown = [(g, e) for g, e in rows if e["ad"]["subscribers"] >= COUNTRY_LINE_MIN]
    lines.append(f"Country by country, sign-ups {span} ({_pct(found['coverage'])} of them carry the place of the click):")
    for g, e in shown:
        ratio = "" if e["quality_ratio"] is None or e["verdict"] == ads_cohorts.TOO_SMALL else \
            f", they open at {_pct(e['quality_ratio'])} of the organic rate, {_money(e['cost_per_reader'])} per reader"
        doubt = (", but the simpler count of who opened anything does not agree, so I keep it and look again "
                 "next week") if e["verdict"] == ads_cohorts.FAILING and not R.confirmed_failing(e) else ""
        lines.append(f"{names.get(g, g)}: {e['ad']['subscribers']:,} new subscribers, "
                     f"{_money(e['cost_per_new_subscriber'])} each{ratio} ({words[e['verdict']]}{doubt}).")
    rest = len(rows) - len(shown)
    if rest:
        lines.append(f"{rest} more countr{'y' if rest == 1 else 'ies'} with under {COUNTRY_LINE_MIN} subscribers each.")
    return lines


NETWORK_NAMES = {"YOUTUBE": "YouTube", "SEARCH": "Search", "CONTENT": "Display", "SEARCH_PARTNERS": "Search partners",
                 "GOOGLE_TV": "Google TV", "MIXED": "Mixed (Discover, Gmail, Maps)"}


def campaign_lines(card: dict) -> list:
    w, p = card["week"], card["previous_week"]
    lines = [f"Last 7 days ({w['start']} to {w['end']}): {_money(w['cost'], 0)} spent, {w['clicks']:,} clicks, "
             f"{w['ads_signups']:.0f} sign-ups counted by Google, {w['new_subscribers']:,} new beehiiv subscribers "
             f"({_money(w['cost_per_new'])} each). The week before: {_money(p['cost'], 0)}, "
             f"{p['new_subscribers']:,} new subscribers ({_money(p['cost_per_new'])} each)."]
    lines += reading_lines(card["reading"])
    regime = card.get("regime")
    if regime and regime > w["end"] - timedelta(days=R.LOOKBACK_DAYS - 1):
        lines.append(f"Read the rest with this in mind: the campaign's current set-up (its countries) began on "
                     f"{regime}. Spend by country and network covers the last 7 days, and placements and search "
                     f"terms the last {R.LOOKBACK_DAYS}, so days before that date show the audience it reached "
                     "then, not the one it reaches now.")
    total = sum(n["cost"] for n in card["networks"].values()) or 1
    mix = ", ".join(f"{NETWORK_NAMES.get(k, k.replace('_', ' ').title())} {_pct(v['cost'] / total)}"
                    for k, v in sorted(card["networks"].items(), key=lambda kv: -kv[1]["cost"]) if v["cost"] / total >= 0.01)
    lines.append(f"Where the money went: {mix}.")
    if card["countries"]:
        top = ", ".join(f"{x['name']} {_pct(x['cost'] / (card['country_total'] or 1))}" for x in card["countries"])
        targeted = ", ".join(card["targeted"]) or "every country (no country is targeted)"
        lines.append(f"Countries by spend: {top}. Targeting: {targeted}.")
    lines += country_lines(card)
    if card["observation"]:
        lines.append(f"Who is seeing the ads, from the placement list: {card['observation']}")
    c = card["concentration"]
    if c and c["top"]:
        lines.append(f"The {c['top']} most shown videos, sites and apps hold {_pct(c['share'], 1)} of the "
                     "impressions, so excluding placements one by one changes little; who sees the ads is "
                     "set by countries and audience.")
    if card["search_note"]:
        lines.append(card["search_note"])
    if card["limited"]:
        lines.append(f"{len(card['limited'])} asset(s) are disapproved or limited by Google's policy review.")
    return lines


def build_report(report: dict, book: dict) -> dict:
    """{"subject", "text", "html", "facts"} from the run's own record."""
    outcome, live, today = report["outcome"], report["live"], report["today"]
    done = outcome["done"]
    kind = "weekly report" if report["weekly"] else "daily watch"
    verb = "change" if len(done) == 1 else "changes"
    subject = (f"{'' if live else '[Dry run] '}Google Ads agent, {kind} {today:%b %-d}: "
               f"{len(done)} {verb}{'' if live else ' it would make'}")
    sections = []   # (heading, [lines])

    changes = []
    for e in done:
        line = A.describe(e) + f". Why: {e['reason']}"
        if e.get("evidence"):
            line += f" {e['evidence']}"
        line += f" (change {e['id']})" if live else " (not applied: dry run)"
        changes.append(line)
    if not changes:
        changes = ["Nothing. No change met the bar this run."]
    sections.append(("What I changed" if live else "What I would have changed", changes))

    earlier = report.get("earlier") or []
    if earlier:
        sections.append(("Changes from earlier runs that no email reached",
                         [f"{A.describe(e)} ({e['when'][:10]}). Why: {e['reason']} {e.get('evidence', '')} "
                          f"(change {e['id']})" for e in earlier]))
    if report["decisions"]:
        sections.append(("Only you can do", report["decisions"]))
    for card in report["campaigns"]:
        state = "" if card["status"] == "ENABLED" else f" ({card['status'].lower()})"
        sections.append((f"{card['name']}{state}, {_money(card['budget'], 0)} a day", campaign_lines(card)))
    held = list(report.get("held") or [])
    held += [f"{A.describe(x['action'])}: not done, {x['why']}." for x in outcome["rejected"]]
    held += [f"{A.describe(x['action'])}: Google refused it ({x['why']})." for x in outcome["failed"]]
    if held:
        sections.append(("Considered and not done", held))
    if report["notes"] or report["model_errors"]:
        sections.append(("Notes", report["notes"] + [f"A model step failed and was skipped: {m}." for m in report["model_errors"]]))
    others = report["other_changes"]
    if others:
        by = {}
        for e in others:
            key = (e["when"][:10], e["client"].replace("_", " ").title(), e["campaign"] or "account")
            by[key] = by.get(key, 0) + 1
        sections.append(("Changes made by someone else",
                         [f"{day}: {n} change(s) through {client} on {where}." for (day, client, where), n in sorted(by.items())]))
    sections.append(("How to stop or undo", [
        "Undo one change: tell Claude Code \"undo Ads agent change N\", or run `ads_agent.py --undo N --live`.",
        "Pause the agent: `gh workflow disable ads-agent.yml`. Make it report only: `gh variable delete ADS_AGENT_LIVE`.",
        f"Hard limit: the account's daily budgets never add up to more than "
        f"{_money(ads_config.TOTAL_DAILY_BUDGET_CAP, 0)} (ads_config.py). Google may spend up to twice a day's "
        "budget on a single day and evens it out over the month.",
        "It never creates or deletes a campaign, and never changes bidding, goals or audiences. It adds a "
        "country only from the two lists in ads_config.py (countries, candidate_countries); switch "
        "`country_tests` off there to stop it testing new ones.",
    ]))

    facts = "\n\n".join(f"{h.upper()}\n" + "\n".join(lines) for h, lines in sections[:-1])
    fallback = (f"{len(done)} {verb} {'made' if live else 'proposed (dry run, nothing applied)'}. "
                "The details are below.")
    if earlier:
        fallback += f" {len(earlier)} earlier change(s) that no email reached are listed too."
    summary = write_summary(facts, fallback) if report["weekly"] else fallback
    if not live:
        summary = "DRY RUN: nothing in the account was changed. " + summary

    text = summary + "\n\n" + "\n\n".join(f"{h.upper()}\n" + "\n".join(f"- {line}" for line in lines) for h, lines in sections)
    esc = html_lib.escape
    blocks = "".join(
        f'<h3 style="font:600 15px Helvetica,Arial,sans-serif;color:#233b47;margin:22px 0 6px">{esc(h)}</h3>'
        '<ul style="margin:0;padding-left:20px">'
        + "".join(f'<li style="margin:0 0 7px">{esc(line)}</li>' for line in lines) + "</ul>"
        for h, lines in sections)
    paragraphs = "".join(f'<p style="margin:0 0 10px">{esc(p)}</p>' for p in summary.split("\n\n"))
    page = ('<div style="font:14px/1.5 Helvetica,Arial,sans-serif;color:#222;max-width:680px">'
            f'{paragraphs}{blocks}'
            f'<p style="color:#888;font-size:12px;margin-top:24px">Google Ads agent, {esc(today.isoformat())} '
            f'(account clock, US Eastern). {"Live" if live else "Dry run"}.</p></div>')
    return {"subject": subject, "text": _clean_keep_lines(text), "html": page, "facts": facts}


def _clean_keep_lines(text: str) -> str:
    return "\n".join(_clean(line) if line.strip() else "" for line in text.split("\n"))


def should_email(report: dict) -> bool:
    """The weekly report always goes out; a daily watch only when it acted, has something to say, or
    an earlier change is still waiting for its email."""
    o = report["outcome"]
    return bool(report["weekly"] or o["done"] or o["failed"] or report["notes"] or report["decisions"]
                or report.get("earlier"))


def unreported(book: dict) -> list:
    """Changes made for real that no email has named yet (Igor's hard rule: every change is emailed)."""
    return [e for e in book["changes"] if e.get("reported") is False and not e.get("dry_run")]


# ---------- commands ----------

def cmd_run(args) -> int:
    today = account_today()
    live = bool(args.live or os.getenv("ADS_AGENT_LIVE") == "1") and not args.dry_run
    book = load_book()
    due = due_modes(book, today)
    weekly = bool(args.weekly or args.creative or (due["weekly"] and not args.daily))
    creative = bool(args.creative or (weekly and due["creative"] and not args.weekly))
    say(f"{today}: {'weekly' if weekly else 'daily'}{' + creative' if creative else ''}, {'LIVE' if live else 'dry run'}")
    waiting = unreported(book)
    report = run_cycle(today, weekly, creative, live, book)
    o = report["outcome"]
    report["earlier"] = waiting
    say(f"changes: {len(o['done'])} done, {len(o['rejected'])} held back by a limit, {len(o['failed'])} refused by Google")
    mail = build_report(report, book)

    emailing = not args.no_email and should_email(report)
    # The log is saved when the account changed, and when a weekly report goes out (so the cycle is
    # not repeated the same day). A local dry run with --no-email leaves no trace. It is saved BEFORE
    # the email, so a change is on record even if the run dies there; such a change stays marked
    # unreported and the next run's email carries it.
    if (live and o["done"]) or (weekly and (live or emailing)):
        stamp = {"day": today.isoformat(), "live": live, "changes": len(o["done"]) if live else 0}
        book["runs"].append({**stamp, "mode": "weekly" if weekly else "daily"})
        if report["creative_done"]:   # a held creative step comes back with the next weekly cycle
            book["runs"].append({**stamp, "mode": "creative"})
        error = save_book(book, f"ads agent: {len(o['done']) if live else 0} change(s) ({today})")
        if error:
            say(f"ledger push failed: {error[:200]}")
            mail["text"] += "\n\nNOTE: the change log could not be pushed to GitHub; the next run may not see these changes."

    sent = False
    if not emailing:
        say("no email this run")
    else:
        import email_transport

        sent = email_transport.send_or_alert(mail["subject"], mail["text"], report_to(), header_tag="ads-agent",
                                             label="Google Ads agent report", from_label="CT Ads Agent",
                                             html=mail["html"])
    owed = unreported(book)
    if sent and owed:
        for e in owed:
            e["reported"] = True
        error = save_book(book, f"ads agent: {len(owed)} change(s) reported by email ({today})")
        if error:
            say(f"ledger push failed: {error[:200]}")
    elif owed:
        say(f"{len(owed)} change(s) not emailed yet; the next run's email will carry them")
    if args.out:   # the same report as a standalone page, for reading in a browser
        made = datetime.now().strftime("%Y-%m-%d %I:%M%p").lower()
        title = html_lib.escape(mail["subject"])
        Path(args.out).write_text(
            f'<!doctype html><html lang="en"><meta charset="utf-8"><title>{title}</title>'
            '<body style="margin:32px auto;max-width:720px;padding:0 16px">'
            f'<h1 style="font:600 22px Helvetica,Arial,sans-serif;color:#233b47;margin:0">{title}</h1>'
            f'<p style="font:13px Helvetica,Arial,sans-serif;color:#888;margin:4px 0 20px">{made}</p>'
            f'{mail["html"]}</body></html>')
    if not ON_CI and args.show:
        print(mail["subject"] + "\n\n" + mail["text"])
    return 1 if o["failed"] or (emailing and not sent) else 0   # a failed run makes GitHub email Igor itself


def cmd_undo(args) -> int:
    live = bool(args.live or os.getenv("ADS_AGENT_LIVE") == "1") and not args.dry_run
    book = load_book()
    entry = next((e for e in book["changes"] if e["id"] == args.undo), None)
    if not entry:
        say(f"no change number {args.undo} in the ledger")
        return 1
    if entry.get("undone"):
        say(f"change {args.undo} was already undone on {entry['undone'][:10]}")
        return 0
    result = A.undo(entry, dry_run=not live)
    if not result["ok"]:
        say(f"undo failed: {result['error']}")
        return 1
    if not live:
        say(f"dry run: Google accepts undoing change {args.undo}; add --live to do it")
        return 0
    entry["undone"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    error = save_book(book, f"ads agent: undid change {args.undo}")
    say(f"undid change {args.undo}" + (f" (ledger push failed: {error[:200]})" if error else ""))
    if not args.no_email:
        import email_transport

        email_transport.send_or_alert(f"Google Ads agent: undid change {args.undo}",
                                      f"Undone: {A.describe(entry)}.", report_to(), header_tag="ads-agent",
                                      label="Google Ads agent undo", from_label="CT Ads Agent")
    return 0


def cmd_status() -> int:
    book = load_book()
    live = os.getenv("ADS_AGENT_LIVE") == "1"
    print(f"Mode here: {'LIVE' if live else 'dry run (ADS_AGENT_LIVE is not 1)'}")
    print(f"Managed campaigns: {len(ads_config.CAMPAIGNS)}; budget cap ${ads_config.TOTAL_DAILY_BUDGET_CAP:.2f} a day")
    print(f"Changes in the ledger: {len(book['changes'])} ({sum(1 for e in book['changes'] if e.get('undone'))} undone, "
          f"{len(unreported(book))} not emailed yet)")
    for mode in ("daily", "weekly", "creative"):
        print(f"Last {mode} run: {last_run(book, mode) or 'never'}")
    if not ON_CI:
        for e in book["changes"][-10:]:
            print(f"  {e['id']:>3} {e['when'][:10]} {'(undone) ' if e.get('undone') else ''}{A.describe(e)}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--daily", action="store_true", help="only the daily watch, even on a Monday")
    ap.add_argument("--weekly", action="store_true", help="run the weekly cycle now")
    ap.add_argument("--creative", action="store_true", help="weekly cycle plus the monthly asset step")
    ap.add_argument("--live", action="store_true", help="apply the changes (default: dry run)")
    ap.add_argument("--dry-run", action="store_true", help="never apply, whatever the environment says")
    ap.add_argument("--no-email", action="store_true")
    ap.add_argument("--show", action="store_true", help="print the report (never on CI)")
    ap.add_argument("--out", help="also write the report to this .html path, as a standalone page")
    ap.add_argument("--undo", type=int, metavar="N", help="reverse change N of the ledger")
    ap.add_argument("--status", action="store_true")
    args = ap.parse_args(argv)
    import secrets_loader

    secrets_loader.materialize_ci_secrets()   # on GitHub Actions the Google token arrives as an env var
    if args.status:
        return cmd_status()
    if args.undo is not None:
        return cmd_undo(args)
    return cmd_run(args)


if __name__ == "__main__":
    sys.exit(main())
