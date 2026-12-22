"""The Google Ads agent's decisions that are arithmetic, not judgement. Pure functions, no network.

Numbers decide here (when a campaign has stopped producing sign-ups, where budget should move, which
asset is clearly the weakest); the model is only asked about language (is this search irrelevant, is
this video unsuitable, write a headline). Every function returns PROPOSED actions in the shape
ads_actions.validate expects, or plain strings for the report. Nothing here is applied until
ads_actions.validate has passed it.

Why these thresholds (sources checked 2026-12-22):
- Google, "About Smart Bidding learning": judge performance over two conversion cycles or two weeks,
  whichever is longer; budget and creative edits do not restart learning, goal and bid-strategy
  changes do. Hence budgets move at most once per 14 days per campaign and never the strategy.
- Google, "Optimization tips for Performance Max": avoid frequent changes to budget, bid strategy or
  campaign status; give a new campaign six weeks. Hence the 20% step, a common practitioner limit
  (Google gives no figure), and no verdict on a campaign's subscribers before it has enough of them.
- Google, "Performance Max best practices for lead generation": review search terms and placement
  reports regularly, add irrelevant terms as negatives, exclude brand terms if brand traffic is not
  wanted, optimise toward lead quality. Hence the weekly search-term and placement passes and the
  quality reading from beehiiv in place of Google's conversion count.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from statistics import median

import ads_actions as A
import ads_cohorts

EVAL_DAYS = 28            # sign-up days in one quality reading
MATURITY_DAYS = 7         # a subscriber needs a week on the list before their opens say anything
MIN_EVAL_DAYS = 7
COST_PER_READER_GAP = 1.25   # a campaign gives budget only when its readers cost 25% more than the best

NO_SIGNUP_DAYS = 3
NO_SIGNUP_MIN_CLICKS = 100
NO_SIGNUP_MIN_SPEND_SHARE = 0.5   # of the budget over those days: the campaign is really running
NO_SIGNUP_PRIOR_DAYS = 14
NO_SIGNUP_PRIOR_PER_DAY = 5.0

ASSET_MIN_IMPRESSIONS = 5000
ASSET_MIN_PEERS = 4
ASSET_WEAK_SHARE = 0.4    # of the median sign-ups per impression of its peers
ASSET_MIN_EXPECTED = 10   # sign-ups the asset would have at the median rate: with fewer, "weak" is noise
                          # (expecting 10 and seeing 3 or fewer happens by chance about 1 time in 100)

PLACEMENT_MIN_SHARE = 0.005
PLACEMENT_MIN_IMPRESSIONS = 2000
SEARCH_TERM_MIN_COST = 3.0
SEARCH_TERM_MAX = 60

# New subscribers nobody has emailed: looked at among sign-ups 10 to 21 days old (regular sends skip
# the first 7 days on the list), reported when at least half of them received nothing.
UNREACHED_FROM, UNREACHED_TO, UNREACHED_SHARE = 10, 21, 0.5


# ---------- daily watch ----------

def no_signups(campaign_id: int, daily: dict, emails_by_day: dict, budget: float, today: date) -> dict | None:
    """Pause a campaign that keeps spending while sign-ups have stopped: `NO_SIGNUP_DAYS` full days
    with real spend and clicks and not one "Submitted Email", after two weeks that averaged at least
    five a day. That pattern means the page, the form or the tracking is broken."""
    recent = [today - timedelta(days=i) for i in range(1, NO_SIGNUP_DAYS + 1)]
    prior = [today - timedelta(days=i) for i in range(NO_SIGNUP_DAYS + 1, NO_SIGNUP_DAYS + NO_SIGNUP_PRIOR_DAYS + 1)]
    cost = sum(daily.get(d, {}).get("cost", 0) for d in recent)
    clicks = sum(daily.get(d, {}).get("clicks", 0) for d in recent)
    signups = sum(emails_by_day.get(d, 0) for d in recent)
    prior_per_day = sum(emails_by_day.get(d, 0) for d in prior) / NO_SIGNUP_PRIOR_DAYS
    if (signups < 1 and clicks >= NO_SIGNUP_MIN_CLICKS
            and cost >= NO_SIGNUP_MIN_SPEND_SHARE * budget * NO_SIGNUP_DAYS
            and prior_per_day >= NO_SIGNUP_PRIOR_PER_DAY):
        return {"type": A.PAUSE_CAMPAIGN, "params": {"campaign_id": campaign_id, "rule": "no_signups"},
                "reason": (f"No sign-up in {NO_SIGNUP_DAYS} days while the campaign spent ${cost:.0f} on "
                           f"{clicks:,} clicks. The page, the email form or the tracking is probably broken."),
                "evidence": (f"Sign-ups recorded by Google Ads in the last {NO_SIGNUP_DAYS} full days: 0. "
                             f"The {NO_SIGNUP_PRIOR_DAYS} days before averaged {prior_per_day:.0f} a day.")}
    return None


def pacing_notes(daily: dict, budget: float, today: date) -> list:
    """Plain-language notes about spend against the budget (no action is taken on them)."""
    notes = []
    yesterday = daily.get(today - timedelta(days=1), {}).get("cost", 0)
    if budget and yesterday > 2.0 * budget:
        notes.append(f"Yesterday's spend was ${yesterday:.2f}, more than twice the ${budget:.2f} daily budget "
                     "(Google's own ceiling for a single day).")
    week = sum(daily.get(today - timedelta(days=i), {}).get("cost", 0) for i in range(1, 8))
    if budget and week > 7 * budget * 1.2:
        notes.append(f"The last 7 days cost ${week:.2f}, over 120% of 7 days of budget (${7 * budget:.2f}).")
    return notes


def locations_plan(campaign_id: int, wanted: list | None, live_targets: list, country_names: dict) -> dict | None:
    """The change that makes a campaign's country targets match the `countries` list Igor wrote in
    ads_config.py, or None when he wrote none or they already match. ads_actions.validate lets it
    through once per campaign: after that a difference is treated as someone's own decision."""
    if not wanted:
        return None
    add, remove = A.location_change(live_targets, wanted)
    if not add and not remove:
        return None
    was = ", ".join(sorted(country_names.get(x["geo"], str(x["geo"])) for x in live_targets)) or "every country"
    return {"type": A.LOCATIONS,
            "params": {"campaign_id": campaign_id, "add": add, "remove": remove,
                       "names": {str(g): country_names.get(g, str(g)) for g in set(add) | {x["geo"] for x in remove}}},
            "reason": "ads_config.py lists these countries for the campaign.",
            "evidence": f"Before the change it was targeting {was}."}


def geography_decision(name: str, cfg: dict, live: list, reading: dict | None, week_cost: float,
                       country_names: dict) -> str | None:
    """The one question the agent puts to Igor instead of acting: a campaign with no country targets
    whose subscribers fail the quality floor. Where a campaign runs is his decision; the agent only
    copies it from ads_config.py."""
    if cfg.get("countries") or live or not reading or reading["verdict"] != ads_cohorts.FAILING:
        return None
    text = (f"{name} has no country targets, so it runs worldwide, and the subscribers it brings open at "
            f"{reading['quality_ratio']:.0%} of the organic rate, under the floor of "
            f"{ads_cohorts.QUALITY_FLOOR:.0%}. It spent ${week_cost:.0f} in the last 7 days. Excluding "
            "placements or search terms cannot fix who a worldwide campaign reaches.")
    proven = cfg.get("proven_countries")
    if proven:
        named = ", ".join(country_names.get(g, str(g)) for g in proven)
        text += (f" My recommendation: restrict it to the countries where its subscribers did open ({named}). "
                 "Say \"restore the countries\" in Claude Code, or copy `proven_countries` into `countries` in "
                 "ads_config.py, and I apply it on the next run. To test other countries, use a separate "
                 "campaign with its own utm_campaign tag, so its subscribers can be told apart.")
    return text


# ---------- the weekly quality reading ----------

def eval_window(today: date, regime_start: date | None) -> tuple | None:
    """(first, last) sign-up day of the quality reading: the four weeks that ended a week ago, cut at
    the day the campaign's current set-up began. None while that leaves under a week."""
    end = today - timedelta(days=MATURITY_DAYS)
    start = end - timedelta(days=EVAL_DAYS - 1)
    if regime_start and regime_start > start:
        start = regime_start
    if (end - start).days + 1 < MIN_EVAL_DAYS:
        return None
    return start, end


def budget_plan(evals: dict, campaigns: dict, cap: float, already_asked=()) -> tuple:
    """(actions, notes). Budget moves from a campaign whose subscribers fail the quality floor, or
    whose readers cost at least 25% more than the best campaign's, to the campaign with the cheapest
    readers that passes the floor. The total never grows: what one campaign gains another gave up.

    evals {campaign_id: ads_cohorts.evaluate(...)}; campaigns {id: {name, status, budget, budget_id,
    budget_shared}} for the managed campaigns; already_asked = campaigns whose failing reading was
    already put to Igor as a question in this report (no second note for those)."""
    notes, actions = [], []
    live = {cid: c for cid, c in campaigns.items()
            if c["status"] == "ENABLED" and not c.get("budget_shared") and cid in evals}
    passing = {cid: evals[cid] for cid in live
               if evals[cid]["verdict"] == ads_cohorts.OK and evals[cid]["cost_per_reader"]}
    failing = [cid for cid in live if evals[cid]["verdict"] == ads_cohorts.FAILING]
    if not passing:
        for cid in failing:
            if cid in already_asked:
                continue
            notes.append(
                f"{live[cid]['name']}: its subscribers open at under half the rate of people who sign up "
                "without an ad, and no other campaign passes the quality floor, so there is nowhere better "
                "to move its budget. I kept the budget and did not shrink the only campaign on my own: "
                "the fix is who the campaign reaches.")
        return actions, notes
    best = min(passing, key=lambda cid: passing[cid]["cost_per_reader"])
    best_cost = passing[best]["cost_per_reader"]
    step = A.LIMITS["budget_max_step"]
    donors = []
    for cid in live:
        if cid == best:
            continue
        e = evals[cid]
        if cid in failing:
            donors.append((cid, "its subscribers fail the quality floor "
                                f"(they open at {e['quality_ratio']:.0%} of the organic rate)"))
        elif (e["verdict"] in (ads_cohorts.OK, ads_cohorts.UNCERTAIN) and e["cost_per_reader"]
              and e["cost_per_reader"] >= COST_PER_READER_GAP * best_cost):
            donors.append((cid, f"a reader costs ${e['cost_per_reader']:.2f} there against "
                                f"${best_cost:.2f} on {live[best]['name']}"))
    room = round(live[best]["budget"] * step, 2)   # the most the receiver may gain in one step
    moved = 0.0
    for cid, why in donors:
        old = live[cid]["budget"]
        give = round(min(old * step, old - A.LIMITS["budget_min"], room - moved), 2)
        if give < 0.5:
            continue
        moved += give
        actions.append({"type": A.BUDGET,
                        "params": {"campaign_id": cid, "budget_id": live[cid]["budget_id"], "old": old,
                                   "new": round(old - give, 2)},
                        "reason": f"Moved ${give:.2f} a day to {live[best]['name']}: {why}.",
                        "evidence": _eval_line(evals[cid])})
    if moved >= 0.5:
        old = live[best]["budget"]
        actions.append({"type": A.BUDGET,
                        "params": {"campaign_id": best, "budget_id": live[best]["budget_id"], "old": old,
                                   "new": round(old + moved, 2)},
                        "reason": f"Received ${moved:.2f} a day: it has the cheapest readers of the campaigns "
                                  "that pass the quality floor.",
                        "evidence": _eval_line(evals[best])})
    total = sum(c["budget"] for c in live.values())
    if total > cap + 0.005:
        notes.append(f"Managed campaigns are budgeted at ${total:.2f} a day, above the ${cap:.2f} cap in "
                     "ads_config.py. I will not add budget anywhere until one of the two changes.")
    return actions, notes


def _eval_line(e: dict) -> str:
    ratio = f"{e['quality_ratio']:.0%}" if e.get("quality_ratio") is not None else "n/a"
    reader = f"${e['cost_per_reader']:.2f}" if e.get("cost_per_reader") else "n/a"
    return (f"Sign-ups {e['start']} to {e['end']}: {e['ad']['subscribers']:,} new subscribers for "
            f"${e['spend']:.0f}, open rate {e['ad']['open_rate']:.1%}, {ratio} of the organic rate, "
            f"{reader} per reader.")


# ---------- search terms ----------

def _brand_phrase(term: str) -> str | None:
    """The whole words of `term` that the brand pattern matched, as a phrase negative."""
    m = A.BRAND_RE.search(term)
    if not m:
        return None
    start, end = m.start(), m.end()
    while start > 0 and not term[start - 1].isspace():
        start -= 1
    while end < len(term) and not term[end].isspace():
        end += 1
    phrase = " ".join(A.words(term[start:end]))
    return phrase or None


def brand_negatives(campaign_id: int, terms: list, negatives: list) -> list:
    """A phrase negative for every brand search that still gets through (Igor's rule: ads are for
    people who never heard of Clearer Thinking)."""
    out, seen = [], set()
    for t in terms:
        if t.get("impressions", 0) < 1 or not A.is_brand(t["term"]):
            continue
        if any(A.blocks(n["text"], n["match_type"], t["term"]) for n in negatives):
            continue
        phrase = _brand_phrase(t["term"])
        if not phrase or phrase in seen:
            continue
        seen.add(phrase)
        hits = [x for x in terms if A.blocks(phrase, "PHRASE", x["term"])]
        out.append({"type": A.NEGATIVE,
                    "params": {"campaign_id": campaign_id, "text": phrase, "match_type": "PHRASE"},
                    "reason": "A search for Clearer Thinking by name: that person already knows us.",
                    "evidence": (f"{len(hits)} search term(s) containing \"{phrase}\" cost "
                                 f"${sum(x['cost'] for x in hits):.2f} in the last 30 days.")})
    return out


def search_terms_to_judge(terms: list, negatives: list) -> list:
    """The costliest searches that are not brand and not yet blocked: what the model is asked about."""
    open_terms = [t for t in terms if t["cost"] >= SEARCH_TERM_MIN_COST and not A.is_brand(t["term"])
                  and not any(A.blocks(n["text"], n["match_type"], t["term"]) for n in negatives)]
    return sorted(open_terms, key=lambda t: -t["cost"])[:SEARCH_TERM_MAX]


# ---------- placements ----------

def placements_to_judge(placements: list, exclusions: list, total_impressions: int) -> list:
    """Placements big enough for an exclusion to matter: at least 0.5% of the campaign's impressions.
    Google's own surfaces cannot be excluded and are left out."""
    excluded = {e["value"] for e in exclusions}
    out = []
    for p in placements:
        if p["type"] == "GOOGLE_PRODUCTS" or p["placement"] in excluded:
            continue
        share = p["impressions"] / total_impressions if total_impressions else 0
        if p["impressions"] >= PLACEMENT_MIN_IMPRESSIONS and share >= PLACEMENT_MIN_SHARE:
            out.append({**p, "share": share})
    return out


def placement_concentration(placements: list, total_impressions: int, top: int = 50) -> dict:
    """How much of the campaign the biggest excludable placements hold: when it is a few percent,
    excluding placements one by one cannot change who sees the ads."""
    rest = sorted((p for p in placements if p["type"] != "GOOGLE_PRODUCTS"), key=lambda p: -p["impressions"])
    top_sum = sum(p["impressions"] for p in rest[:top])
    return {"top": min(top, len(rest)), "impressions": top_sum,
            "share": (top_sum / total_impressions) if total_impressions else 0.0}


PLACEMENT_KIND = {"YOUTUBE_VIDEO": "youtube_video", "YOUTUBE_CHANNEL": "youtube_channel",
                  "WEBSITE": "website", "MOBILE_APPLICATION": "mobile_app"}


def placement_action(p: dict, reason: str) -> dict | None:
    kind = PLACEMENT_KIND.get(p["type"])
    if not kind:
        return None
    value = p["placement"] if kind != "website" else re.sub(r"^https?://", "", p["placement"].lower()).strip("/")
    return {"type": A.PLACEMENT, "params": {"kind": kind, "value": value, "label": p["name"][:80]},
            "reason": reason,
            "evidence": f"{p['impressions']:,} impressions in the last 30 days ({p.get('share', 0):.1%} of the campaign)."}


# ---------- assets ----------

def weakest_assets(campaign_id: int, assets: list) -> list:
    """At most one pause per kind of asset: the one whose sign-ups per impression are under 40% of
    its peers' median, among assets shown at least 5,000 times in the window and often enough that
    the median rate would have given them 10 sign-ups. A wide margin on purpose: Performance Max
    shows assets in combinations, so small differences mean nothing, and zero sign-ups where one was
    expected is no evidence at all."""
    out, groups = [], {}
    for a in assets:
        if a["status"] == "ENABLED" and a["field_type"] in A.ASSET_MIN and a["impressions"] >= ASSET_MIN_IMPRESSIONS:
            groups.setdefault((a["asset_group_id"], a["field_type"]), []).append(a)
    for (group_id, field_type), peers in sorted(groups.items()):
        if len(peers) < ASSET_MIN_PEERS:
            continue
        rate = lambda a: a["conversions"] / a["impressions"]  # noqa: E731
        mid = median(rate(a) for a in peers)
        judged = [a for a in peers if mid * a["impressions"] >= ASSET_MIN_EXPECTED]
        if mid <= 0 or not judged:
            continue
        worst = min(judged, key=rate)
        if rate(worst) >= ASSET_WEAK_SHARE * mid:
            continue
        label = worst["text"] or worst["name"] or f"asset {worst['asset_id']}"
        out.append({"type": A.PAUSE_ASSET,
                    "params": {"campaign_id": campaign_id, "asset_group_id": group_id,
                               "asset_id": worst["asset_id"], "field_type": field_type, "label": label[:80]},
                    "reason": "The weakest of its kind by a wide margin.",
                    "evidence": (f"{worst['conversions']:.0f} sign-ups on {worst['impressions']:,} impressions "
                                 f"in 30 days ({1000 * rate(worst):.2f} per 1,000) where the median rate would "
                                 f"have given about {mid * worst['impressions']:.0f}: a median of "
                                 f"{1000 * mid:.2f} per 1,000 for the {len(peers)} {field_type.replace('_', ' ').lower()} "
                                 "assets shown at least 5,000 times.")})
    return out


def text_slots(assets: list) -> dict:
    """{(asset_group_id, field_type): free places} for headlines, long headlines and descriptions."""
    out = {}
    for group_id in sorted({a["asset_group_id"] for a in assets}):
        for field_type, most in A.TEXT_MAX_COUNT.items():
            free = most - A.enabled_count(assets, group_id, field_type)
            if free > 0:
                out[(group_id, field_type)] = free
    return out


def disapproved(assets: list) -> list:
    return [a for a in assets if a["status"] == "ENABLED" and a.get("approval") in ("DISAPPROVED", "APPROVED_LIMITED")]
