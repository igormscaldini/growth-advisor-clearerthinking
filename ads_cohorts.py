"""What a Google Ads campaign really buys: new beehiiv subscribers, and whether they open.

Google Ads counts "Submitted Email" events, which run 1.4 to 1.9 times the new beehiiv records and say
nothing about whether anyone reads. The agent therefore judges every campaign on the people it added
to the list, found by the campaign's `utm_campaign` tag in beehiiv, against people who signed up on a
tool on the same days without an ad (the organic baseline).

The measures, per campaign and evaluation window:
- new subscribers: records whose FIRST campaign tag is the campaign's, minus invalid and pending ones.
- open rate: emails opened / emails received, pooled over those subscribers.
- quality ratio: that open rate over the rate organic sign-ups of the SAME sign-up days would give
  (direct standardisation by day: a cohort that is younger than the baseline opens less for that reason
  alone, every group opens its first emails at 15 to 23 percent). 1.0 = as good as organic.
- cost per reader: spend / (new subscribers x open rate), the dollars it takes to add one expected
  open to an edition, which is what goal 4 (average unique opens per campaign) counts.

Since 2026-12-24 a campaign's tag arrives with three parts Google fills in per click (parse_tag):
where the person was, the device and the asset group. beehiiv stores no country, so this is what
lets one campaign be read country by country (country_readings).

Pure functions over the slimmed rows of beehiiv_walk.py; the source rules (what is an ad sign-up, what
is a tool sign-up, which records are not subscribers) are the Nov 18 report's, imported, not copied.
"""
from __future__ import annotations

import importlib.util
import random
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover - Python 3.8
    from backports.zoneinfo import ZoneInfo

ROOT = Path(__file__).parent
_spec = importlib.util.spec_from_file_location(
    "subscribers_by_month_rules", ROOT / "reports" / "subscribers_by_month_2026-11-18_src" / "analysis.py")
rules = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rules)

CAMPAIGNS_FIELD = "UTM Campaigns (Comma-Separated)"
ACCOUNT_TZ = ZoneInfo("America/New_York")  # the Google Ads account clock; spend is booked on its days
ORGANIC = "organic"
RECEIVED, OPENED = 1, 2                    # positions in a row's `st` list (beehiiv_walk.STAT_FIELDS)

QUALITY_FLOOR = 0.5        # a cohort that opens at under half the organic rate fails
MAX_INVALID_SHARE = 0.08   # ...and so does one where more than 8% of records are invalid addresses
MIN_COHORT = 150           # subscribers who received an email, on each side, before any verdict
MIN_BASE_EMAILS_PER_DAY = 30
BOOTSTRAP_REPS = 400
BOOTSTRAP_SEED = 20261222

OK, UNCERTAIN, FAILING, TOO_SMALL = "ok", "uncertain", "failing", "too small to judge"

# A tag as the ad's landing URL carries it: the campaign's tag, then what Google fills in for each
# click, in this order (ads_actions.tracking_tag writes it, parse_tag reads it).
TAG_SEP = "__"
TAG_FIELDS = ("geo", "device", "asset_group")
DEVICES = {"m": "phone", "t": "tablet", "c": "computer"}


# ---------- reading one record ----------

def parse_tag(entry: str) -> dict:
    """One tag split into its parts: `rationality_test_pmax__1023191__m__6627175966` is the campaign
    tag, the id of the place the click came from (a city, region or country in Google's list), the
    device and the asset group. A part Google left empty or unfilled, and every part of a tag written
    before 2026-12-24, comes back as None."""
    parts = (entry or "").split(TAG_SEP)
    found = dict(zip(TAG_FIELDS, parts[1:]))

    def number(key):
        return int(found[key]) if found.get(key, "").isdigit() else None
    return {"tag": parts[0], "geo": number("geo"),
            "device": found.get("device") if found.get("device") in DEVICES else None,
            "asset_group": number("asset_group")}


def first_tag_parts(row: dict) -> dict:
    """The parsed tag of the visit that created the subscriber: the first entry of the tools' ordered
    list, or beehiiv's own utm_campaign when the list is empty."""
    listed = rules.tokens((row.get("cf") or {}).get(CAMPAIGNS_FIELD), ",")
    if listed:
        return parse_tag(listed[0])
    native = (row.get("utm_campaign") or "").strip().lower()
    return parse_tag("" if native in rules.BLANK else native)


def first_campaign_tag(row: dict) -> str:
    return first_tag_parts(row)["tag"]


def signup_day(row: dict) -> date:
    return datetime.fromtimestamp(row["created"], tz=timezone.utc).astimezone(ACCOUNT_TZ).date()


def group_of(row: dict, tags) -> str | None:
    """The campaign tag (one of `tags`), ORGANIC for a tool sign-up that carried no ad, else None."""
    tag = first_campaign_tag(row)
    if tag in tags:
        return tag
    if rules.bucket(row) == rules.TOOLS and (row.get("utm_channel") or "").lower() != "import":
        return ORGANIC
    return None


def received(row: dict) -> int:
    return int((row.get("st") or [0, 0, 0, 0])[RECEIVED] or 0)


def opened(row: dict) -> int:
    return int((row.get("st") or [0, 0, 0, 0])[OPENED] or 0)


# ---------- one cohort ----------

def cohort_stats(rows: list) -> dict:
    """Counts and the pooled open rate of one group of records."""
    statuses = defaultdict(int)
    for r in rows:
        statuses[r.get("status") or "unknown"] += 1
    subs = [r for r in rows if rules.is_subscriber(r)]
    reached = [r for r in subs if received(r) >= 1]
    emails, opens = sum(received(r) for r in reached), sum(opened(r) for r in reached)
    return {
        "records": len(rows),
        "subscribers": len(subs),
        "invalid_share": (statuses.get("invalid", 0) / len(rows)) if rows else 0.0,
        "statuses": dict(statuses),
        "reached": len(reached),
        "emails_received": emails,
        "emails_opened": opens,
        "open_rate": opens / emails if emails else 0.0,
        "opened_any_share": (sum(1 for r in reached if opened(r) >= 1) / len(reached)) if reached else 0.0,
    }


def _by_day(rows: list) -> dict:
    """{sign-up day: [emails received, emails opened]} over subscribers who received an email."""
    out = defaultdict(lambda: [0, 0])
    for r in rows:
        if rules.is_subscriber(r) and received(r) >= 1:
            cell = out[signup_day(r)]
            cell[0] += received(r)
            cell[1] += opened(r)
    return out


def standardized_ratio(ad_rows: list, base_rows: list, min_base_emails: int = MIN_BASE_EMAILS_PER_DAY) -> dict:
    """The ad cohort's open rate over the rate the baseline would show with the ad cohort's mix of
    sign-up days. Days on which the baseline received fewer than `min_base_emails` emails are left
    out of both sides."""
    ad, base = _by_day(ad_rows), _by_day(base_rows)
    emails = opens = expected = 0.0
    days = 0
    for day, (rec, opn) in ad.items():
        b_rec, b_opn = base.get(day, (0, 0))
        if b_rec < min_base_emails:
            continue
        days += 1
        emails += rec
        opens += opn
        expected += rec * (b_opn / b_rec)
    rate = opens / emails if emails else 0.0
    expected_rate = expected / emails if emails else 0.0
    return {"rate": rate, "expected_rate": expected_rate,
            "ratio": (rate / expected_rate) if expected_rate else None,
            "days": days, "emails": int(emails)}


def bootstrap_ratio_interval(ad_rows: list, base_rows: list, reps: int = BOOTSTRAP_REPS,
                             seed: int = BOOTSTRAP_SEED) -> tuple | None:
    """95% interval of the standardised ratio, resampling subscribers (not emails: one person's
    emails are not independent) on both sides."""
    if not ad_rows or not base_rows:
        return None
    rng = random.Random(seed)
    values = []
    for _ in range(reps):
        a = rng.choices(ad_rows, k=len(ad_rows))
        b = rng.choices(base_rows, k=len(base_rows))
        ratio = standardized_ratio(a, b)["ratio"]
        if ratio is not None:
            values.append(ratio)
    if len(values) < reps * 0.9:
        return None
    values.sort()
    return values[int(0.025 * len(values))], values[min(len(values) - 1, int(0.975 * len(values)))]


def verdict(ad: dict, base: dict, interval: tuple | None) -> str:
    """FAILING only when the whole interval sits under the floor (or invalid addresses pile up), OK only
    when the whole interval sits above it: a noisy week must not move money."""
    if ad["reached"] < MIN_COHORT or base["reached"] < MIN_COHORT or interval is None:
        return TOO_SMALL
    if ad["invalid_share"] > MAX_INVALID_SHARE:
        return FAILING
    low, high = interval
    if high < QUALITY_FLOOR:
        return FAILING
    if low >= QUALITY_FLOOR:
        return OK
    return UNCERTAIN


# ---------- one campaign over one window ----------

def evaluate(rows: list, tag: str, spend_by_day: dict, start: date, end: date, *, member=None,
             spend: float | None = None, interval_from: int = 1) -> dict:
    """Everything the agent needs to know about one campaign's subscribers who signed up on
    [start, end] (account-clock days), with the spend of the same days.

    `member` narrows the ad side to part of the campaign (one country: a test on the row), in which
    case `spend` is that part's spend. The organic side is always everyone. `interval_from` skips the
    resampling for a cohort with fewer reached subscribers than that (no verdict is possible under
    MIN_COHORT anyway, and a dozen small countries would cost a minute)."""
    tags = {tag}
    ad_rows, base_rows = [], []
    for r in rows:
        if r.get("created") is None or not (start <= signup_day(r) <= end):
            continue
        group = group_of(r, tags)
        if group == tag:
            if member is None or member(r):
                ad_rows.append(r)
        elif group == ORGANIC:
            base_rows.append(r)
    ad, base = cohort_stats(ad_rows), cohort_stats(base_rows)
    std = standardized_ratio(ad_rows, base_rows)
    enough = ad["reached"] >= max(interval_from, 1) and base["reached"] >= 1
    interval = bootstrap_ratio_interval(ad_rows, base_rows) if enough else None
    if spend is None:
        spend = sum(v for d, v in spend_by_day.items() if start <= d <= end)
    readers = ad["subscribers"] * ad["open_rate"]
    return {
        "tag": tag, "start": str(start), "end": str(end), "spend": round(spend, 2),
        "ad": ad, "organic": base,
        "quality_ratio": std["ratio"], "expected_open_rate": std["expected_rate"],
        "ratio_interval": interval, "verdict": verdict(ad, base, interval),
        "cost_per_new_subscriber": (spend / ad["subscribers"]) if ad["subscribers"] else None,
        "cost_per_reader": (spend / readers) if readers > 0 else None,
        "new_per_day": ad["subscribers"] / ((end - start).days + 1),
    }


def country_readings(rows: list, tag: str, start: date, end: date, country_of: dict,
                     spend_by_country: dict) -> dict:
    """The same reading per country of the click, for the subscribers whose tag names a place.

    country_of {place id from the tag: country id}; spend_by_country {country id: dollars over the
    window}. Returns {"tagged": subscribers of the campaign in the window, "located": those whose tag
    names a place in a known country, "coverage": located / tagged, "countries": {country id:
    evaluate(...)}}. A country is only judged on its own subscribers; the organic side is everyone."""
    def country(r):
        return country_of.get(first_tag_parts(r)["geo"])
    mine = [r for r in rows if r.get("created") is not None and start <= signup_day(r) <= end
            and first_campaign_tag(r) == tag and rules.is_subscriber(r)]
    located = [r for r in mine if country(r) is not None]
    out = {}
    for cid in sorted({country(r) for r in located}):
        out[cid] = evaluate(rows, tag, {}, start, end, member=lambda r, cid=cid: country(r) == cid,
                            spend=float(spend_by_country.get(cid, 0.0)), interval_from=MIN_COHORT)
        out[cid]["simple_check"] = simple_check(rows, tag, start, end,
                                                places={p for p, c in country_of.items() if c == cid})
    return {"tagged": len(mine), "located": len(located),
            "coverage": (len(located) / len(mine)) if mine else 0.0, "countries": out}


def unreached(rows: list, start: date, end: date) -> dict:
    """How many subscribers who signed up from `start` to `end` have not been sent a single email.
    A subscriber who hears nothing for weeks is cold by the time the first email arrives, whatever
    brought them in, so the agent reports it."""
    people = [r for r in rows if r.get("created") is not None and rules.is_subscriber(r)
              and start <= signup_day(r) <= end]
    silent = sum(1 for r in people if received(r) == 0)
    return {"start": start, "end": end, "people": len(people), "unreached": silent,
            "share": (silent / len(people)) if people else None}


def simple_check(rows: list, tag: str, start: date, end: date, places=None) -> dict:
    """The simplest valid reading of the same question, written apart from the functions above on
    purpose: of the people who received at least one email, what share opened at least one, ad
    sign-ups against tool sign-ups without an ad, same sign-up days. The weekly report prints it
    beside the main ratio; if the two ever point in opposite directions, distrust both.
    `places` (a set of place ids) narrows the ad side to the tags that name one of them."""
    counts = {"ad": [0, 0], "organic": [0, 0]}
    for r in rows:
        ts = r.get("created")
        if ts is None or r.get("status") in ("invalid", "pending"):
            continue
        day = datetime.fromtimestamp(ts, tz=timezone.utc).astimezone(ACCOUNT_TZ).date()
        if day < start or day > end:
            continue
        stats = r.get("st") or [0, 0, 0, 0]
        if not stats[1]:
            continue
        cf = r.get("cf") or {}
        listed = [t.strip().lower() for t in str(cf.get(CAMPAIGNS_FIELD) or "").split(",") if t.strip()]
        first = listed[0] if listed else (r.get("utm_campaign") or "").strip().lower()
        media = [m.strip().lower() for m in str(cf.get("UTM Media (Comma-Separated)") or "").split(",") if m.strip()]
        tools = [t.strip().lower() for t in str(cf.get("Tools Tried (Pipe-Separated)") or "").split("|") if t.strip()]
        pieces = first.split("__")
        if pieces[0] == tag:   # the tag's own name, without the per-click parts
            if places is not None and not (len(pieces) > 1 and pieces[1].isdigit() and int(pieces[1]) in places):
                continue
            key = "ad"
        elif (tools and tools[0] != "who attracts you" and (r.get("utm_channel") or "").lower() != "import"
              and (not media or media[0] not in ("cpc", "paid_social"))
              and (r.get("utm_medium") or "").lower() not in ("cpc", "paid_social")):
            key = "organic"
        else:
            continue
        counts[key][0] += 1
        counts[key][1] += 1 if stats[2] else 0
    ad_share = counts["ad"][1] / counts["ad"][0] if counts["ad"][0] else None
    org_share = counts["organic"][1] / counts["organic"][0] if counts["organic"][0] else None
    return {"ad_people": counts["ad"][0], "ad_opened_any": ad_share,
            "organic_people": counts["organic"][0], "organic_opened_any": org_share,
            "ratio": (ad_share / org_share) if ad_share is not None and org_share else None}
