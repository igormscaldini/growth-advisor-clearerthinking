"""2026 year review: the numbers behind the deck "Clearer Thinking: 2026 results and 2027 goals".

    .venv/bin/python reports/year_review_2026_src/analysis.py [--tools-only]

--tools-only recounts the table of sign-ups per tool and writes it into the two files below, leaving
every other number as it was (a full run re-reads the live dashboard snapshot, which moves by the hour).

Reads the raw pulls in data/ (gitignored: the sponsor terms are private and the subscriber walk is
large; fetch_data.py and fetch_subscriptions.py write them) and writes two files:

- datapoints.json, beside this file: aggregates that are safe in this public repo (revenue by line,
  results against goals, subscribers by source and by tool). No sponsor's rate, cap or amount.
- data/deck_numbers.json: the same plus the per-deal sponsorship table, revenue by month in its four
  parts and the three costs (ads, coaching fees, perks), for the deck only.

Every rule is a pure function here and is tested in tests/test_year_review_2026.py. The source of a
subscriber comes from the rules of the Nov 18 report (subscribers_by_month_2026-11-18_src/analysis.py),
the one place they are defined; the 2026 targets are read from GOALS.md.
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
DATA = HERE / "data"
ENGAGED_COUNTS = ROOT / "reports" / "engaged_readers_2027-01-01_src" / "counts.json"   # the engaged-subscribers count
RULES_FILE = ROOT / "reports" / "subscribers_by_month_2026-11-18_src" / "analysis.py"
EARLIER_WALK = ROOT / "reports" / "net_growth_diagnosis_2026-11-27_src" / "data" / "subscriptions_now.jsonl"

_spec = importlib.util.spec_from_file_location("subscribers_by_month_rules", RULES_FILE)
rules = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rules)

_spec = importlib.util.spec_from_file_location("growth_goals", ROOT / "goals.py")
_goals = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_goals)
goals_section, goal_targets = _goals.goals_section, _goals.goal_targets   # how GOALS.md is read: goals.py

# ---------- sponsorships ----------

CHANNELS = ("newsletter", "blog", "podcast", "youtube")
# A session that arrived from an email is someone who already counted as an open of that email, so
# its page views are not a new impression (Igor's rule, 2026-12-31). Any sender's email is left out,
# not only ours: the stricter reading, and the difference is a few dozen views per article.
EMAIL_MEDIA = {"email", "newsletter"}
WEBMAIL_SOURCES = ("mail.google.com", "mail.yahoo.com", "outlook.live.com", "mail.proton.me")


def is_email_session(source: str, medium: str) -> bool:
    source, medium = (source or "").strip().lower(), (medium or "").strip().lower()
    return medium in EMAIL_MEDIA or source in WEBMAIL_SOURCES or source.endswith(".beehiiv.com")


def non_email_views(rows: list) -> int:
    """Page views of an article from sessions that did not start in an email.
    rows: [{"source", "medium", "views"}] for one article."""
    return sum(r["views"] for r in rows if not is_email_session(r["source"], r["medium"]))


def billable(rate_cpm: float, impressions: float, cap=None) -> float:
    """What a deal bills: its rate per 1,000 impressions, held to its cap when it has one."""
    if impressions < 0 or rate_cpm < 0:
        raise ValueError("impressions and rate cannot be negative")
    amount = rate_cpm * impressions / 1000
    return round(min(amount, cap) if cap is not None else amount, 2)


def week_impressions(week: dict, opens_by_post: dict, views_by_slug: dict, youtube_views: dict,
                     podcast_default: int, earlier_weeks: dict) -> dict:
    """The impressions of one sponsored week, per channel, from the week's entry in the terms file.

    newsletter  total opens of the week's posts; or, with "newsletter_estimate_from_week", the
                newsletter figure of that earlier week (the actual opens so far are kept beside it)
    blog        non-email page views of the article; or the earlier week's, the same way
    podcast     downloads of the episode when a reading exists, else podcast_default (an estimate)
    youtube     public views of the video
    "estimated" lists the channels whose figure is an estimate.
    """
    out = {"label": week["label"], "estimated": []}
    actual_opens = sum(opens_by_post[p] for p in week.get("posts") or [])
    if week.get("newsletter_estimate_from_week"):
        out["newsletter"] = earlier_weeks[week["newsletter_estimate_from_week"]]["newsletter"]
        out["newsletter_so_far"] = actual_opens
        out["estimated"].append("newsletter")
    else:
        out["newsletter"] = actual_opens
    actual_blog = non_email_views(views_by_slug.get(week.get("blog_slug"), []))
    if week.get("blog_estimate_from_week"):
        out["blog"] = earlier_weeks[week["blog_estimate_from_week"]]["blog"]
        out["blog_so_far"] = actual_blog
        out["estimated"].append("blog")
    else:
        out["blog"] = actual_blog
    podcast = week.get("podcast")
    if podcast and podcast.get("downloads") is not None:
        out["podcast"] = podcast["downloads"]
    elif podcast:
        out["podcast"] = podcast_default
        out["estimated"].append("podcast")
    else:
        out["podcast"] = 0
    out["youtube"] = youtube_views[week["youtube"]] if week.get("youtube") else 0
    return out


def deal_estimate(deal: dict) -> dict:
    """One CPM deal: impressions per channel and the bill under its caps.

    deal = {"sponsor", "rate_cpm", "week_cap" (None or dollars), "deal_cap" (None or dollars),
            "weeks": [week_impressions rows]}
    Each week is held to week_cap, then the sum of the weeks to deal_cap.
    """
    weeks, uncapped_total = [], 0.0
    for w in deal["weeks"]:
        impressions = {c: int(w.get(c) or 0) for c in CHANNELS}
        total = sum(impressions.values())
        uncapped = billable(deal["rate_cpm"], total)
        uncapped_total += uncapped
        weeks.append({**w, **impressions, "impressions": total, "uncapped": uncapped,
                      "amount": billable(deal["rate_cpm"], total, deal.get("week_cap"))})
    amount = sum(w["amount"] for w in weeks)
    if deal.get("deal_cap") is not None:
        amount = min(amount, deal["deal_cap"])
    return {"sponsor": deal["sponsor"], "rate_cpm": deal["rate_cpm"], "week_cap": deal.get("week_cap"),
            "deal_cap": deal.get("deal_cap"), "weeks": weeks,
            "impressions": sum(w["impressions"] for w in weeks),
            "by_channel": {c: sum(w[c] for w in weeks) for c in CHANNELS},
            "uncapped": round(uncapped_total, 2), "amount": round(amount, 2),
            "capped": round(amount, 2) < round(uncapped_total, 2)}


def estimate_deals(terms: dict, opens_by_post: dict, views_by_slug: dict, youtube_views: dict) -> list:
    """Every CPM deal of the terms file, estimated."""
    out = []
    for deal in terms["deals"]:
        weeks = {}
        for week in deal["weeks"]:
            weeks[week["label"]] = week_impressions(week, opens_by_post, views_by_slug, youtube_views,
                                                    terms["podcast_estimate_per_episode"], weeks)
        out.append(deal_estimate({**deal, "weeks": list(weeks.values())}))
    return out


# ---------- revenue ----------

def revenue_lines(stripe_by_category: dict, navigator_share: float, manual: dict) -> list:
    """Every 2026 revenue line, largest first, with its share of the total.

    stripe_by_category: data_layer.stripe_revenue_by_category for the year (net of refunds).
    navigator_share: share of subscription invoice revenue that is the Navigator (coaching) tier.
    manual: {label: dollars} for the lines that never pass through our Stripe account.
    """
    if not 0 <= navigator_share <= 1:
        raise ValueError("navigator_share is a share between 0 and 1")
    subs = stripe_by_category.get("subscriptions", 0.0)
    lines = {
        "CT+ Navigator (coaching)": subs * navigator_share,
        "CT+ Explorer and Supporter": subs * (1 - navigator_share),
        "Cognitive Assessment": stripe_by_category.get("cognitive", 0.0),
        "Personality report PDF": stripe_by_category.get("pdf", 0.0),
        "Other Stripe (donations, deck, tips)": stripe_by_category.get("other", 0.0) + stripe_by_category.get("tips", 0.0),
    }
    lines.update(manual)
    total = sum(lines.values())
    out = [{"line": k, "amount": round(v, 2), "share": round(v / total, 4) if total else 0.0} for k, v in lines.items()]
    return sorted(out, key=lambda r: -r["amount"])


def group_lines(lines: list, groups: dict) -> list:
    """Sum revenue lines into named groups ({group: [line names]}), largest first. A line in no group
    raises, so nothing is dropped silently."""
    by_line = {r["line"]: r["amount"] for r in lines}
    named = {name for names in groups.values() for name in names}
    missing = set(by_line) - named
    if missing:
        raise ValueError(f"lines in no group: {sorted(missing)}")
    total = sum(by_line.values())
    out = [{"group": g, "amount": round(sum(by_line.get(n, 0.0) for n in names), 2)} for g, names in groups.items()]
    for r in out:
        r["share"] = round(r["amount"] / total, 4) if total else 0.0
    return sorted(out, key=lambda r: -r["amount"])


def month_end_values(history: list) -> list:
    """[the first day's value, then the last value of each month] from a daily series
    [{"date": "YYYY-MM-DD", "mrr": x}] in date order."""
    if not history:
        return []
    last_of_month = {}
    for row in history:
        last_of_month[row["date"][:7]] = row["mrr"]
    return [history[0]["mrr"]] + [last_of_month[m] for m in sorted(last_of_month)]


def navigator_share(by_product: list) -> float:
    """Share of the year's subscription invoice revenue billed for a Navigator plan."""
    total = sum(p["revenue"] for p in by_product)
    return sum(p["revenue"] for p in by_product if "navigator" in p["product"].lower()) / total if total else 0.0


# ---------- subscribers ----------

STUDY, TOOLS, ADS, PARTNERS, OTHER = "study", "tools", "ads", "partners", "other"
SOURCE_OF_BUCKET = {
    rules.STUDY: STUDY,
    rules.TOOLS: TOOLS,
    rules.ADS: ADS, rules.PARTNER_ADS: ADS,
    rules.LEAF: PARTNERS,
    rules.FORMS: OTHER, rules.PODCAST: OTHER, rules.RECOMMENDATIONS: OTHER, rules.UPLOADS: OTHER,
}
SOURCE_LABELS = {
    STUDY: "Who Attracts You study (viral)",
    TOOLS: "Tools, organic (search, shares, direct)",
    ADS: "Paid ads (ours and partner-branded)",
    PARTNERS: "Partner batches (Leaf students)",
    OTHER: "Forms, workshops, podcast, other uploads",
}
MIN_RECEIVED = 4          # fewer emails than this says nothing about whether someone reads
READER_OPEN_RATE = 0.30   # a reader opens at least this share of the emails they receive
SETTLED_DAYS = 60         # a sign-up is judged as reader or not once it is this old
GONE = "deleted"          # in an earlier walk, absent from this one: removed from beehiiv since
DAY = 86400


def source_of(row: dict):
    """The deck's source group of a raw walk row; None for the Jan 1 upload of December 2025
    sign-ups, which are not 2026 intake."""
    return SOURCE_OF_BUCKET.get(rules.bucket(row))


def compact(row: dict) -> dict:
    sent, received, opened, clicked = (list(row.get("st") or []) + [0, 0, 0, 0])[:4]
    return {"id": row["id"], "status": row.get("status"), "created": row["created"],
            "source": source_of(row), "received": received or 0, "opened": opened or 0}


def add_deleted(now_recs: list, old_recs: list) -> list:
    """now_recs plus every record of an earlier walk that is gone now (status GONE, stats as they
    were), so that people removed from beehiiv still count as sign-ups of the year."""
    seen = {r["id"] for r in now_recs}
    gone = [{**r, "status": GONE} for r in old_recs if r["id"] not in seen]
    return list(now_recs) + gone


def is_signup(rec: dict) -> bool:
    """A real subscriber at some point: never the addresses that failed validation."""
    return rec["status"] not in rules.NOT_SUBSCRIBERS


def by_source(recs: list, as_of_ts: int, settled_days: int = SETTLED_DAYS) -> list:
    """Per source, for the sign-ups of the year:

    signups        people who joined (invalid and pending addresses left out)
    share          of all sign-ups with a source
    still_pct      share still subscribed (status active)
    open_rate      unique opens / emails received, pooled over everyone who received at least
                   MIN_RECEIVED emails, whether or not they later left
    Among the sign-ups at least settled_days old ("settled", old enough to have received a few
    weeks of emails), out of every 100:
    readers_per_100       still subscribed and opening at least READER_OPEN_RATE of their emails
    never_opened_per_100  still subscribed, received at least MIN_RECEIVED emails, opened none
    left_per_100          no longer subscribed
    """
    agg = defaultdict(Counter)
    for r in recs:
        if r["source"] is None or not is_signup(r):
            continue
        a = agg[r["source"]]
        a["signups"] += 1
        active = r["status"] == "active"
        a["active"] += active
        judged = r["received"] >= MIN_RECEIVED
        if judged:
            a["received"] += r["received"]
            a["opened"] += r["opened"]
        if as_of_ts - r["created"] >= settled_days * DAY:
            a["settled"] += 1
            if not active:
                a["left"] += 1
            elif judged and r["opened"] == 0:
                a["never_opened"] += 1
            elif judged and r["opened"] / r["received"] >= READER_OPEN_RATE:
                a["readers"] += 1
    total = sum(a["signups"] for a in agg.values())
    out = []
    for source, a in agg.items():
        n, settled = a["signups"], a["settled"]
        per_100 = lambda key: round(100 * a[key] / settled, 1) if settled else None  # noqa: E731
        out.append({
            "source": source, "label": SOURCE_LABELS[source], "signups": n,
            "share": round(n / total, 4) if total else 0.0,
            "active": a["active"], "still_pct": round(a["active"] / n, 4),
            "open_rate": round(a["opened"] / a["received"], 4) if a["received"] else None,
            "settled": settled, "readers": a["readers"],
            "readers_per_100": per_100("readers"), "never_opened_per_100": per_100("never_opened"),
            "left_per_100": per_100("left"),
        })
    return sorted(out, key=lambda r: -r["signups"])


def all_sources(rows: list) -> dict:
    """The all-sources row, rebuilt from by_source rows."""
    n, settled = sum(r["signups"] for r in rows), sum(r["settled"] for r in rows)
    active, readers = sum(r["active"] for r in rows), sum(r["readers"] for r in rows)
    return {"signups": n, "active": active, "still_pct": round(active / n, 4) if n else 0.0,
            "settled": settled, "readers": readers,
            "readers_per_100": round(100 * readers / settled, 1) if settled else None}


def by_month(recs: list) -> dict:
    """{"2026-03": {source: sign-ups}} by UTC month of creation."""
    out = defaultdict(Counter)
    for r in recs:
        if r["source"] is not None and is_signup(r):
            out[datetime.fromtimestamp(r["created"], tz=timezone.utc).strftime("%Y-%m")][r["source"]] += 1
    return {month: dict(counts) for month, counts in sorted(out.items())}


# ---------- sign-ups by tool ----------

# Public names of the tools that can reach the table, by tool_key. Any other tool is shown in title case.
TOOL_NAMES = {
    "who attracts you": "Who Attracts You study",
    "ultimate personality test": "Ultimate Personality Test",
    "how rational are you really": "How Rational Are You, Really?",
    "philosophical beliefs": "Philosophical Beliefs",
    "unique traits test": "Unique Traits Test",
    "intrinsic values test": "Intrinsic Values Test",
    "value of your time calculator": "Value of Your Time Calculator",
    "gender continuum test": "Gender Continuum Test",
    "artificial intelligence quiz": "Artificial Intelligence Quiz",
    "biosafety quiz": "Biosafety Quiz",
    "worlds biggest problems quiz": "World's Biggest Problems Quiz",
    "imposter syndrome": "Imposter Syndrome Test",
}
# A partner tag names a tool by its page address, which for this one is not the name the tool writes.
TOOL_ALIASES = {"can you guess which charities work": "charity effectiveness"}


def tool_key(name: str) -> str:
    """One spelling per tool: lower case, no punctuation, no leading "the". The tools list writes
    "the ultimate personality test", some records "ultimate personality test", and a partner tag
    "worlds_biggest_problems_quiz" for "world's biggest problems quiz"."""
    words = re.sub(r"[^a-z0-9 ]", "", str(name).lower().replace("_", " ").replace("-", " ")).split()
    key = " ".join(words[1:] if words[:1] == ["the"] else words)
    return TOOL_ALIASES.get(key, key)


def old_tools(row: dict) -> list:
    """The tools of the field written from March 10 to 31 (a list), lower case, blanks dropped."""
    value = (row.get("cf") or {}).get(rules.OLD_TOOLS_FIELD)
    names = value if isinstance(value, list) else [value] if isinstance(value, str) else []
    return [t for t in (str(n).strip().lower() for n in names) if t not in rules.BLANK]


def partner_tool(row: dict):
    """The tool of a partner-branded page, read off the first MailList Accelerator tag
    ("partner___tool_name"); None without a tag."""
    tags = rules.tokens((row.get("cf") or {}).get(rules.MLA_FIELD), ",")
    return tool_key(tags[0].split("___")[-1]) or None if tags else None


# Joined through a partner's batch or beehiiv's recommendation network: a tool on the record came later.
NOT_THROUGH_A_TOOL = (rules.LEAF, rules.RECOMMENDATIONS)


def signup_tool(row: dict):
    """The tool a subscriber signed up through, as a tool_key; None when the record does not say.

    From March 31 the tools write an ordered list, whose first entry is the sign-up visit. From
    March 10 to 31 they wrote the older field (a list too; its first entry is used). Before March 10
    sign-ups reached beehiiv as batch uploads with no tool on them, so a tool on such a record comes
    from a later visit and is not used. A study sign-up with no tool (its dating-app opt-in) belongs
    to the study. A partner-branded sign-up has no tool of its own: its tag names it."""
    if rules.bucket(row) in NOT_THROUGH_A_TOOL:
        return None
    when = rules.created(row)
    if when >= rules.TOOLS_FROM:
        tools = rules.tools_tried(row)
        if tools:
            return tool_key(tools[0]) or None
        if rules.from_study(row):
            return tool_key(rules.STUDY_TOOL)
    elif when >= rules.API_FROM:
        old = old_tools(row)
        if old:
            return tool_key(old[0]) or None
    if rules.from_partner_ads(row):
        return partner_tool(row)
    return None


def is_paid(row: dict) -> bool:
    """The visit that created the subscriber came from an ad: ours (the first visit's medium) or a
    partner-branded MailList Accelerator page. Everything else is organic, forms and uploaded lists
    included. Read from the ad test itself, not from the bucket, which files a study sign-up that
    came from an ad under the study."""
    return rules.from_ads(row) or rules.from_partner_ads(row)


def by_tool(rows, top: int = 10) -> dict:
    """Sign-ups of the year per sign-up tool, split into paid and organic, from raw walk rows.

    tools    the `top` tools with the most sign-ups, largest first (ties by name)
    others   every other tool together, with how many tools that is
    no_tool  sign-ups whose record names no sign-up tool, and the bucket each sits in
    total    the three parts added up: every sign-up with a source, as in by_source
    """
    counts, no_tool, buckets = defaultdict(Counter), Counter(), Counter()
    for row in rows:
        if source_of(row) is None or not is_signup(row):
            continue
        side = "paid" if is_paid(row) else "organic"
        tool = signup_tool(row)
        if tool is None:
            no_tool[side] += 1
            buckets[rules.bucket(row)] += 1
        else:
            counts[tool][side] += 1

    def line(c, **more):
        return {**more, "paid": c["paid"], "organic": c["organic"], "signups": c["paid"] + c["organic"]}

    ranked = sorted(counts.items(), key=lambda kv: (-(kv[1]["paid"] + kv[1]["organic"]), kv[0]))
    rest = sum((c for _, c in ranked[top:]), Counter())
    return {
        "tools": [line(c, tool=key, label=TOOL_NAMES.get(key, key.title())) for key, c in ranked[:top]],
        "others": line(rest, tools=len(ranked[top:])),
        "no_tool": line(no_tool, by_bucket=dict(buckets.most_common())),
        "total": line(sum(counts.values(), Counter()) + no_tool),
    }


# ---------- goals ----------

# Igor, 2027-01-01, third and last instruction of the day: "For the open per campaigns in 2026, use the
# average of November". Before it: "the average of the past two months" (November and December, 93,401),
# then "opens per campaign in the past month" (December, 83,100). None is the dashboard's rolling 90 days.
OPENS_FROM, OPENS_TO = date(2026, 11, 1), date(2026, 11, 30)
FRESH_DAYS = 3  # an edition younger than this is still collecting opens (the goal's own rule)


def opens_window(first: date, last: date, today: date, fresh_days: int = FRESH_DAYS) -> dict:
    """The arguments that make data_layer.beehiiv_avg_unique_opens_per_campaign average the regular
    editions dated first..last, leaving out those younger than fresh_days on `today`. That function
    counts back window_days - 1 days from the `today` it is given and drops its last fresh_days."""
    anchor = last + timedelta(days=1)
    newest = min(last, today - timedelta(days=fresh_days))
    return {"today": anchor, "window_days": (anchor - first).days + 1, "fresh_days": (anchor - newest).days}


# ---------- plans: what moved MRR ----------

NOT_PLANS = ("incomplete", "incomplete_expired")                       # never paid
TIERS = (("Navigator", "Navigator"), ("Explorer", "Explorer"), ("Plus - Supporter", "Supporter"))
DAYS_PER_MONTH = 30.4                                                  # as in data_layer._to_monthly


def days_between(first: str, last: str) -> int:
    return (date.fromisoformat(last) - date.fromisoformat(first)).days


def plan_tier(plan: dict) -> str:
    name = " ".join(plan["products"])
    return next((tier for mark, tier in TIERS if mark in name), "Earlier Supporter plan")


def live(plan: dict, day: str) -> bool:
    """Counted in MRR on `day` (ISO dates), by the dashboard's rule (data_layer.stripe_mrr_history):
    from the day a plan starts through the day it ends, that last day included."""
    return (plan["status"] not in NOT_PLANS and plan["created"] <= day
            and (plan["ended_at"] is None or plan["ended_at"] >= day))


def mrr_on(plans: list, day: str) -> float:
    return round(sum(p["monthly"] for p in plans if live(p, day)), 2)


def mrr_bridge(plans: list, start: str, end: str) -> dict:
    """What moved MRR between two days: the plans live on `start` and gone by `end`, and the reverse.
    A plan that started and ended in between is in neither, and changes nothing."""
    def side(group):
        tiers = {}
        for p in group:
            row = tiers.setdefault(plan_tier(p), {"plans": 0, "monthly": 0.0})
            row["plans"], row["monthly"] = row["plans"] + 1, round(row["monthly"] + p["monthly"], 2)
        return {"plans": len(group), "monthly": round(sum(p["monthly"] for p in group), 2), "by_tier": tiers}
    lost = [p for p in plans if live(p, start) and not live(p, end)]
    won = [p for p in plans if not live(p, start) and live(p, end)]
    tenure = defaultdict(list)
    for p in lost:
        tenure[plan_tier(p)].append(days_between(p["created"], p["ended_at"]))
    return {"start": start, "end": end, "mrr_start": mrr_on(plans, start), "mrr_end": mrr_on(plans, end),
            "lost": {**side(lost), "reasons": dict(Counter(p.get("reason") or "none given" for p in lost)),
                     "days_as_member": {tier: sorted(days) for tier, days in tenure.items()}},
            "won": side(won)}


def tier_flow(plans: list, tier: str, days: list) -> list:
    """One tier between consecutive days: plans live at the start, joined (started after the first day,
    up to the second), left (what the count needs to add up) and live at the end. Team test plans,
    cancelled within a day of starting, are left out."""
    mine = [p for p in plans if plan_tier(p) == tier and p["status"] not in NOT_PLANS
            and not (p["ended_at"] and days_between(p["created"], p["ended_at"]) <= 1)]
    rows = []
    for first, last in zip(days, days[1:]):
        start, end = sum(live(p, first) for p in mine), sum(live(p, last) for p in mine)
        joined = sum(first < p["created"] <= last for p in mine)
        rows.append({"to": last, "start": start, "joined": joined, "left": start + joined - end, "end": end,
                     "mrr_end": mrr_on(plans, last)})
    return rows


def tier_months(plans: list, tier: str, first: str, last: str) -> float:
    """Plan-months of one tier between two days, both included (a month = DAYS_PER_MONTH days)."""
    total = 0
    for p in plans:
        if plan_tier(p) == tier and p["status"] not in NOT_PLANS:
            total += max(0, days_between(max(p["created"], first), min(p["ended_at"] or last, last)) + 1)
    return total / DAYS_PER_MONTH


# ---------- costs: coaching fees and perks ----------

def coaching_cost(ledger: dict, plans: list) -> dict:
    """Fees owed to the coaching partner: the sessions it reported, plus an estimate for the period it
    has not reported yet, at the sessions per Navigator-month of the reported periods. The low and high
    estimates use the slowest and the busiest reported period."""
    rate = ledger["rate_usd"]
    windows = [(w["sessions"], tier_months(plans, "Navigator", w["from"], w["to"])) for w in ledger["navigator_sessions"]]
    sessions, months = sum(s for s, _ in windows), sum(m for _, m in windows)
    gap = tier_months(plans, "Navigator", ledger["estimate_from"], ledger["estimate_to"])
    estimate = gap * sessions / months
    by_window = [gap * s / m for s, m in windows]
    trials = sum(t["sessions"] for t in ledger["trial_sessions"])
    return {"reported_sessions": sessions, "trial_sessions": trials, "reported_usd": round((sessions + trials) * rate, 2),
            "sessions_per_navigator_month": round(sessions / months, 3), "unreported_navigator_months": round(gap, 1),
            "estimated_sessions": round(estimate), "estimated_usd": round(estimate * rate, 2),
            "estimate_low_usd": round(min(by_window) * rate, 2), "estimate_high_usd": round(max(by_window) * rate, 2),
            "total_usd": round((sessions + trials + estimate) * rate, 2)}


def perk_bounds(rows: list) -> list:
    """(earliest, latest) ISO date each perk request can have; None = no limit on that side.

    The sheet is filled from the top and most rows carry no date. A row's own date is its form
    timestamp or, failing that, the start of the person's Stripe plan nearest to the dates above it
    (someone who came back has several). An own date older than the rows above means the person
    subscribed long before asking, and is ignored. A request is then no older than the newest own
    date at or above it, and no newer than the first own date at or below it."""
    own, newest = [], None
    for r in rows:
        options = [r["finished"]] if r.get("finished") else (r.get("subscriptions") or [])
        pick = min(options, key=lambda d: abs(days_between(newest or d, d))) if options else None
        if pick and (newest is None or pick >= newest):
            newest = pick
            own.append(pick)
        else:
            own.append(None)
    bounds, earliest, latest = [], None, None
    later = []
    for d in reversed(own):
        latest = d or latest
        later.append(latest)
    for d, upper in zip(own, reversed(later)):
        earliest = d or earliest
        bounds.append((earliest, upper))
    return bounds


def perks_cost(rows: list, year: int) -> dict:
    """Cost of the perks requested in `year`: "inside" = requests that can only be in that year,
    "maybe" = undated requests between the last date of another year and the first date of this one
    (or the other way round). The last rows of the sheet have nothing below them and take the year above."""
    out = {key: {"requests": 0, "perks": 0.0, "shipping": 0.0} for key in ("inside", "maybe")}
    money = lambda v: float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0.0  # noqa: E731
    for r, (low, high) in zip(rows, perk_bounds(rows)):
        first, last = (low or "0000")[:4], (high or low or "9999")[:4]
        key = "inside" if first == last == str(year) else "maybe" if first <= str(year) <= last else None
        if key:
            out[key]["requests"] += 1
            out[key]["perks"] += sum(money(c) for c in r["costs"])
            out[key]["shipping"] += money(r["shipment_cost"])
    for part in out.values():
        part["perks"], part["shipping"] = round(part["perks"], 2), round(part["shipping"], 2)
        part["total"] = round(part["perks"] + part["shipping"], 2)
    return out


# ---------- revenue by month ----------

SPONSOR_LINE = "Content sponsorships"
MONTH_NUMBERS = {name: i + 1 for i, name in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())}


def week_month(label: str, year: int = 2026) -> str:
    """"Nov 14" -> "2026-11". A January week is the tail of a deal of the year before (podcast reads
    that air in January) and stays in its December."""
    number = MONTH_NUMBERS[label[:3]]
    return f"{year}-12" if number == 1 else f"{year}-{number:02d}"


def revenue_by_month(stripe_monthly: dict, dated: dict, deals: list, line_totals: dict) -> list:
    """Revenue per month in four parts: memberships (Stripe subscriptions), other Stripe sales,
    sponsorships, and the other lines that never pass through Stripe.

    dated = {line: [[month, dollars, why], ...]} for the hand-kept lines. A deal billed per impression
    goes to the months of its sponsored weeks, in proportion to each week's amount. Every line in
    line_totals has to add up to its total, or this raises: no dollar is placed twice or dropped."""
    months = {m: {"memberships": v.get("subscriptions", 0.0), "other_stripe": sum(x for k, x in v.items() if k != "subscriptions"),
                  "sponsorships": 0.0, "other": 0.0} for m, v in sorted(stripe_monthly.items())}
    placed = defaultdict(float)

    def add(line, month, dollars):
        months[month]["sponsorships" if line == SPONSOR_LINE else "other"] += dollars
        placed[line] += dollars
    for line, rows in dated.items():
        for month, dollars, *_ in rows:
            add(line, month, dollars)
    for deal in deals:
        weeks = sum(w["amount"] for w in deal["weeks"])
        for w in deal["weeks"]:
            if weeks:
                add(SPONSOR_LINE, week_month(w["label"]), w["amount"] * deal["amount"] / weeks)
    for line, total in line_totals.items():
        if abs(placed[line] - total) > 0.01:
            raise ValueError(f"{line}: {placed[line]:,.2f} placed in months, {total:,.2f} in the total")
    return [{"month": m, **{k: round(v, 2) for k, v in parts.items()}, "total": round(sum(parts.values()), 2)}
            for m, parts in months.items()]


MRR_FROM, MRR_TO = "2026-11-30", "2026-12-31"                            # the month-end peak and the year end
NAVIGATOR_DAYS = ["2026-07-31", "2026-08-31", "2026-09-30", "2026-10-31", "2026-11-30", "2026-12-31"]


def goal_row(name: str, target: float, actual: float, unit: str = "", lower_is_better: bool = False) -> dict:
    """One line of results against goals. progress is actual / target (target / actual for a rank),
    met is whether the target was reached."""
    if target <= 0 or actual <= 0:
        raise ValueError("target and actual must be positive")
    progress = target / actual if lower_is_better else actual / target
    met = actual <= target if lower_is_better else actual >= target
    return {"goal": name, "target": target, "actual": actual, "unit": unit,
            "progress": round(progress, 4), "met": met}


# ---------- the run ----------

def read_json(path: Path):
    return json.loads(path.read_text())


def read_jsonl(path: Path) -> list:
    with path.open() as f:
        return [json.loads(line) for line in f]


def load_rows(now_file: Path, old_file: Path) -> list:
    """The raw rows of the 2026 walk, plus those of the Nov 27 walk that have been deleted since."""
    return add_deleted(read_jsonl(now_file), read_jsonl(old_file) if old_file.exists() else [])


def load_subscribers(now_file: Path, old_file: Path) -> list:
    return [compact(r) for r in load_rows(now_file, old_file)]


WALK = DATA / "subscriptions_2026.jsonl"
OUTPUTS = (HERE / "datapoints.json", DATA / "deck_numbers.json")   # public aggregates; the deck's private numbers


def tool_block(raw: list) -> dict:
    """by_tool plus the ad sign-ups of January to March that no record marks as ads (the Nov 18
    report's estimate): they sit under "organic" in the table."""
    estimate = sum(m["ads_untagged_est"] for m in read_json(RULES_FILE.parent / "datapoints.json")["months"])
    return {**by_tool(raw), "untagged_ads_estimate": estimate}


def refresh_tools_only() -> None:
    """Recount the per-tool table and write it into the two existing output files, every other number
    left as it was read. A full run re-reads the live dashboard snapshot, whose list size and rolling
    opens move by the hour, and with them the wording of slides nobody asked to change."""
    block = tool_block(load_rows(WALK, EARLIER_WALK))
    for path in OUTPUTS:
        numbers = read_json(path)
        if block["total"]["signups"] != numbers["subscribers"]["all"]["signups"]:
            raise SystemExit(f"the per-tool table does not add up to the sign-ups in {path.name}")
        numbers["subscribers"]["by_tool"] = block
        path.write_text(json.dumps(numbers, indent=1))
    print_tools(block)


def print_tools(table: dict) -> None:
    rows = table["tools"] + [{"label": f"Other tools ({table['others']['tools']})", **table["others"]},
                             {"label": "No tool on record", **table["no_tool"]}, {"label": "Total", **table["total"]}]
    for r in rows:
        print(f"  {r['label']:42s} paid {r['paid']:>8,} organic {r['organic']:>8,} all {r['signups']:>8,}")


REVENUE_GROUPS = {
    "Coaching and CT+ memberships": ["CT+ Navigator (coaching)", "CT+ Explorer and Supporter"],
    "Content sponsorships": ["Content sponsorships"],
    "One-time products (Cognitive Assessment, PDF, other)": ["Cognitive Assessment", "Personality report PDF",
                                                             "Other Stripe (donations, deck, tips)"],
    "Partner work (MailList Accelerator, affiliates)": ["MailList Accelerator", "Affiliates"],
    "beehiiv ad network": ["beehiiv ad network"],
}


def main() -> None:
    terms = read_json(DATA / "sponsor_terms.json")
    posts = {p["id"]: p["opens"] or 0 for p in read_json(DATA / "posts.json")}
    youtube = {vid: v["views"] for vid, v in read_json(DATA / "youtube.json").items()}
    deals = estimate_deals(terms, posts, read_json(DATA / "blog_views.json"), youtube)
    sponsorships = round(terms["pre_season"]["amount"] + terms["flat_fees"]["amount"] + sum(d["amount"] for d in deals), 2)

    stripe = read_json(DATA / "stripe.json")
    snapshot = read_json(ROOT / "frontend" / "public" / "snapshot.json")
    manual = {name: sum(row["amount"] for row in rows) for name, rows in snapshot["manual_revenue"]["lines"].items()}
    share = navigator_share(stripe["by_product"])
    lines = revenue_lines(stripe["by_category"], share, {
        "Content sponsorships": sponsorships, "MailList Accelerator": manual["MLA"],
        "Affiliates": manual["Affiliates"], "beehiiv ad network": manual["Beehiiv Ad Network"]})
    total = round(sum(r["amount"] for r in lines), 2)

    misc = read_json(DATA / "misc.json")
    targets = [number for _, number in goal_targets(goals_section((ROOT / "GOALS.md").read_text(), 2026))]
    engaged = read_json(ENGAGED_COUNTS)["chosen_definition"]
    december = misc["gsc_monthly"]["2026-12"]
    opens = read_json(DATA / "opens.json")
    goals = [
        goal_row("Total revenue", targets[0], total, "$"),
        goal_row("Active paying subscribers", targets[1], stripe["active_subs"]),
        goal_row('Google position for "personality test" (US, December)', targets[2], round(december["us"]["position"], 1),
                 lower_is_better=True),
        goal_row("Average unique opens per campaign", targets[3], opens["avg_unique_opens"]),
        goal_row("Monthly recurring revenue", targets[4], stripe["current_mrr"], "$"),
        goal_row("Engaged subscribers", targets[5], engaged["members"]),
    ]

    # the three additions of 2027-01-01: revenue by month, what moved MRR in December, the three costs
    plans = read_json(DATA / "plans.json")
    by_line = {r["line"]: r["amount"] for r in lines}
    dated = {k: v for k, v in read_json(DATA / "manual_dates.json").items() if k != "note"}
    months = revenue_by_month(stripe["monthly_by_category"], dated, deals, {name: by_line[name] for name in dated})
    bridge = mrr_bridge(plans, MRR_FROM, MRR_TO)
    navigators = tier_flow(plans, "Navigator", NAVIGATOR_DAYS)
    coaching = coaching_cost(read_json(DATA / "coaching_ledger.json"), plans)
    perks = perks_cost(read_json(DATA / "perks.json")["rows"], 2026)
    costs = {"ads": round(misc["ads"]["spend_usd"], 2), "coaching": coaching, "perks": perks,
             "total": round(misc["ads"]["spend_usd"] + coaching["total_usd"] + perks["inside"]["total"], 2),
             "navigator_revenue": by_line["CT+ Navigator (coaching)"]}

    public = {
        "as_of": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "revenue": {"total": total, "lines": lines, "groups": group_lines(lines, REVENUE_GROUPS),
                    "navigator_share_of_subscriptions": round(share, 4),
                    "stripe_gross": stripe["stripe_metrics"]["gross_usd"], "stripe_refunded": stripe["stripe_metrics"]["refunded_usd"],
                    "stripe_by_month": {m: round(sum(d.values()), 2) for m, d in stripe["monthly_by_category"].items()},
                    "mrr_start": stripe["mrr_history"][0]["mrr"], "mrr_now": stripe["current_mrr"]},
        "mrr_month_ends": month_end_values(stripe["mrr_history"]),
        "new_and_cancelled_plans": {r["month"]: [r["new"], r["cancelled"]] for r in stripe["new_subs_monthly"]
                                    if r["month"].startswith("2026")},
        "sponsorships": {"total": sponsorships, "cpm_deals": round(sum(d["amount"] for d in deals), 2),
                         "impressions_by_channel": {c: sum(d["by_channel"][c] for d in deals) for c in CHANNELS}},
        "goals": goals,
        "revenue_by_month": [{"month": r["month"], "total": r["total"]} for r in months],
        "mrr_change": {**bridge, "lost": {k: v for k, v in bridge["lost"].items() if k != "days_as_member"},
                       "navigators": navigators},
        "opens": {"avg_unique_opens": opens["avg_unique_opens"], "editions_count": opens["campaigns_count"],
                  "since": opens["since"], "until": opens["until"],
                  "editions": [{k: e[k] for k in ("date", "recipients", "unique_opens")} for e in opens["editions"]],
                  "dashboard_rolling_90_days": snapshot["snapshots"]["avg_unique_opens_per_campaign"]["avg_unique_opens"]},
        "search": {m: {k: (round(v["position"], 2) if v else None) for k, v in row.items()} for m, row in misc["gsc_monthly"].items()},
        "ads_spend": round(misc["ads"]["spend_usd"], 2),
        "list": {"active_now": snapshot["snapshots"]["total_subscribers"],
                 # two or more opens in 60 days, on the list 60 days or more (Igor's definition of 2027-01-01)
                 "engaged_subscribers": engaged["members"], "engaged_read": engaged["read"],
                 "engaged_goal_2027": engaged["goal_2027"]["target"]},
    }
    if WALK.exists():
        raw = load_rows(WALK, EARLIER_WALK)
        recs = [compact(r) for r in raw]
        tools = tool_block(raw)
        del raw
        as_of = read_json(DATA / "walk_meta.json")["walked_at"]
        rows = by_source(recs, as_of)
        if tools["total"]["signups"] != sum(r["signups"] for r in rows):
            raise SystemExit("the per-tool table does not add up to the sign-ups by source")
        judged = [r for r in recs if r["source"] is not None and is_signup(r) and r["received"] >= MIN_RECEIVED]
        public["subscribers"] = {"by_source": rows, "all": all_sources(rows), "by_month": by_month(recs),
                                 "open_rate_all": round(sum(r["opened"] for r in judged) / sum(r["received"] for r in judged), 4),
                                 "deleted_since_nov_27": sum(r["status"] == GONE for r in recs),
                                 "by_tool": tools,
                                 "rules": {"min_received": MIN_RECEIVED, "reader_open_rate": READER_OPEN_RATE,
                                           "settled_days": SETTLED_DAYS}}
    OUTPUTS[0].write_text(json.dumps(public, indent=1))
    OUTPUTS[1].write_text(json.dumps(
        {**public, "deals": deals, "terms_note": terms["note"], "months": months, "costs": costs,
         "mrr_change": {**bridge, "navigators": navigators}}, indent=1))

    print(f"total revenue {total:,.0f} of {targets[0]:,.0f} ({total / targets[0]:.1%}); sponsorships {sponsorships:,.0f}")
    for r in public["revenue"]["groups"]:
        print(f"  {r['group']:55s} {r['amount']:>10,.0f}  {r['share']:.1%}")
    print("  by month:", " ".join(f"{r['month'][5:]}:{r['total'] / 1000:.1f}k" for r in months))
    print(f"  MRR {bridge['start']} {bridge['mrr_start']:,.0f} -> {bridge['end']} {bridge['mrr_end']:,.0f}: lost {bridge['lost']['plans']} plans "
          f"({bridge['lost']['monthly']:,.0f}), won {bridge['won']['plans']} ({bridge['won']['monthly']:,.0f}); Navigators "
          + " ".join(f"{r['to'][5:7]}: +{r['joined']} -{r['left']} = {r['end']}" for r in navigators))
    print(f"  costs: ads {costs['ads']:,.0f}, coaching {coaching['total_usd']:,.0f} (reported {coaching['reported_usd']:,.0f}, estimated "
          f"{coaching['estimated_usd']:,.0f}, range {coaching['estimate_low_usd']:,.0f} to {coaching['estimate_high_usd']:,.0f}), perks "
          f"{perks['inside']['total']:,.0f} for {perks['inside']['requests']} requests (maybe {perks['maybe']['total']:,.0f} more, "
          f"{perks['maybe']['requests']} requests); total {costs['total']:,.0f}")
    for d in deals:
        print(f"  deal {d['sponsor']:14s} impressions {d['impressions']:>8,} uncapped {d['uncapped']:>9,.0f} billed {d['amount']:>9,.0f}")
    if "subscribers" in public:
        print_tools(public["subscribers"]["by_tool"])
    for r in public.get("subscribers", {}).get("by_source", []):
        print(f"  {r['label']:42s} {r['signups']:>8,} {r['share']:.1%} still {r['still_pct']:.0%} open {r['open_rate']:.1%} "
              f"readers/100 {r['readers_per_100']} never/100 {r['never_opened_per_100']} left/100 {r['left_per_100']}")


if __name__ == "__main__":
    refresh_tools_only() if "--tools-only" in sys.argv[1:] else main()
