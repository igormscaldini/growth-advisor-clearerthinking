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

# Countries. A campaign is read country by country once at least this share of its subscribers carry
# a tag that names the place of the click (so for about five weeks after the tag change, nothing here
# moves). A country on test is dropped early when it takes more than a third of the week's spend
# before there are enough subscribers to judge it: that is how a worldwide campaign became an India
# campaign in spring 2026. A test that is still too small to judge after eight weeks is left running
# and no longer holds up the next test.
COUNTRY_MIN_COVERAGE = 0.8
COUNTRY_TEST_MAX_SPEND_SHARE = 0.35
COUNTRY_TEST_SETTLE_DAYS = 56

# After a tag change the sign-up path is watched for these days: if Google keeps counting sign-ups
# while none reaches the list under the campaign's tag, the change is taken back.
TAG_WATCH_FROM, TAG_WATCH_TO = 2, 10
TAG_WATCH_MIN_SIGNUPS = 20
CREATIVE_SETTLE_DAYS = 14     # asset numbers are read only after this many days of the current set-up
LOOKBACK_DAYS = 30            # the longest window the weekly report reads (search terms, placements, assets)
NOT_SERVING_SHARE = 0.10      # of the daily budget: under this, the campaign has almost stopped
SERVING_BEFORE_SHARE = 0.50   # the day before still spent this much: the stop is new
TAG_FILL_SETTLE_DAYS = 7    # the 7-day tag check lies wholly after the change once it is older than this
TAG_FILL_MIN_CLICKS = 100
TAG_FILL_MIN_SHARE = 0.5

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


def serving_note(daily: dict, budget: float, today: date, reasons=(), always: bool = False) -> str | None:
    """Say so when an enabled campaign has almost stopped showing ads: yesterday it spent under
    NOT_SERVING_SHARE of its budget. A campaign that goes quiet (a review, a policy or a billing
    problem) changes nothing in the account, so nothing else would report it. Said on the day it
    starts (the day before still spent over half the budget), and in every weekly report while it
    lasts (`always`). reasons = Google's own status reasons for the campaign and its asset groups."""
    cost = lambda back: daily.get(today - timedelta(days=back), {}).get("cost", 0)  # noqa: E731
    if not budget or cost(1) >= NOT_SERVING_SHARE * budget:
        return None
    if not always and cost(2) < SERVING_BEFORE_SHARE * budget:
        return None
    said = ", ".join(dict.fromkeys(r.replace("_", " ").lower() for r in reasons)) or "none given"
    return (f"Yesterday it spent ${cost(1):.2f} of its ${budget:.2f} daily budget (${cost(2):.2f} the day before): "
            f"it has almost stopped showing ads. Google's status for it: {said}.")


def _named(ids, names: dict) -> str:
    return ", ".join(sorted(names.get(g, str(g)) for g in ids))


def locations_plan(campaign_id: int, wanted: list | None, live_targets: list, country_names: dict,
                   ledger: list = ()) -> dict | None:
    """The change that makes a campaign's country targets match the `countries` list in ads_config.py,
    the first time the agent meets the campaign. None when there is no list, when they match, or when
    the agent has set this campaign's countries before: from then on they move on evidence only
    (restrict_plan, country_plan), and a difference someone made by hand is left alone."""
    if not wanted or A.location_changes(list(ledger), campaign_id):
        return None
    add, remove = A.location_change(live_targets, wanted)
    if not add and not remove:
        return None
    was = _named((x["geo"] for x in live_targets), country_names) or "every country"
    return {"type": A.LOCATIONS,
            "params": {"campaign_id": campaign_id, "add": add, "remove": remove, "rule": A.LOC_CONFIG,
                       "names": {str(g): country_names.get(g, str(g)) for g in set(add) | {x["geo"] for x in remove}}},
            "reason": "ads_config.py lists these countries for the campaign.",
            "evidence": f"Before the change it was targeting {was}."}


def regime_start(cfg: dict, ledger: list, campaign_id: int) -> date | None:
    """First day of the campaign's current set-up: the later of the date in ads_config.py and the day
    after the agent last reset its countries (applied the list, or cut back to it). Subscribers from
    before that day are left out of the reading. Single countries dropped or put on test do not
    restart it: those are judged country by country."""
    days = [date.fromisoformat(cfg["regime_start"])] if cfg.get("regime_start") else []
    days += [A._when(e) + timedelta(days=1) for e in A.location_changes(ledger, campaign_id)
             if A.location_rule(e) in (A.LOC_CONFIG, A.LOC_RESTRICT)]
    return max(days) if days else None


def dropped_countries(ledger: list, campaign_id: int) -> set:
    """Countries the agent took off this campaign for cause. It does not put them back by itself."""
    return {x["geo"] for e in A.location_changes(ledger, campaign_id)
            if A.location_rule(e) in (A.LOC_DROP, A.LOC_CROWDED) for x in e["params"].get("remove") or []}


def tested_countries(ledger: list, campaign_id: int) -> dict:
    """{country id: day its test began} for every candidate the agent ever added."""
    return {g: A._when(e) for e in A.location_changes(ledger, campaign_id)
            if A.location_rule(e) == A.LOC_TEST for g in e["params"].get("add") or []}


def confirmed_failing(e: dict | None) -> bool:
    """A failing verdict that the independent simple count agrees with: of the people sent an email,
    a smaller share of the ad subscribers than of the organic ones opened anything. The two readings
    are computed apart on purpose, and a country change is only made when both point the same way
    (a dropped country is not brought back by the agent). A cohort that fails on invalid addresses
    needs no second opinion."""
    if not e or e.get("verdict") != ads_cohorts.FAILING:
        return False
    if (e.get("ad") or {}).get("invalid_share", 0) > ads_cohorts.MAX_INVALID_SHARE:
        return True
    ratio = (e.get("simple_check") or {}).get("ratio")
    return ratio is not None and ratio < 1.0


def restrict_plan(campaign_id: int, cfg: dict, live_targets: list, reading: dict | None, country_names: dict,
                  ledger: list) -> dict | None:
    """Back to the proven countries when the campaign's subscribers fail the quality floor while it
    reaches further than its list in ads_config.py: no country target at all (Google reads that as
    every country) or countries outside the list. Excluding placements or search terms cannot fix
    who a campaign reaches; its countries can."""
    core = list(cfg.get("countries") or [])
    live = {x["geo"] for x in live_targets}
    if not core or not confirmed_failing(reading) or (live and live <= set(core)):
        return None
    keep = (live & set(core)) or (set(core) - dropped_countries(ledger, campaign_id)) or set(core)
    add, remove = A.location_change(live_targets, sorted(keep))
    was = _named(live, country_names) or "every country (it had no country target)"
    return {"type": A.LOCATIONS,
            "params": {"campaign_id": campaign_id, "add": add, "remove": remove, "rule": A.LOC_RESTRICT,
                       "names": {str(g): country_names.get(g, str(g)) for g in set(add) | {x["geo"] for x in remove}}},
            "reason": (f"Its subscribers open at {reading['quality_ratio']:.0%} of the organic rate, under the floor "
                       f"of {ads_cohorts.QUALITY_FLOOR:.0%}, and it was reaching beyond the countries where its "
                       "subscribers are known to open. The reading starts again from tomorrow."),
            "evidence": f"Before the change it was targeting {was}. " + _eval_line(reading)}


def country_plan(campaign_id: int, cfg: dict, live_targets: list, reading: dict | None, by_country: dict | None,
                 week_spend: dict, ledger: list, today: date, country_names: dict, tests_on: bool = True) -> list:
    """The agent's own country decisions, each on that country's own subscribers:

    1. a country on test that takes over a third of the week's spend before it can be judged is dropped;
    2. a country whose subscribers fail the quality floor is dropped (never the last one);
    3. when the campaign passes the floor and nothing is waiting to be judged, the next candidate
       countries from ads_config.py go on test.

    by_country = ads_cohorts.country_readings(...) or None; week_spend {country id: dollars, last 7
    days}. Steps 2 and 3 need the tag to name the place for most subscribers (COUNTRY_MIN_COVERAGE)."""
    live = {x["geo"]: x for x in live_targets}
    countries = (by_country or {}).get("countries") or {}
    verdict = lambda g: (countries.get(g) or {}).get("verdict")  # noqa: E731
    tested = tested_countries(ledger, campaign_id)
    waiting = {g for g, began in tested.items() if g in live
               and verdict(g) not in (ads_cohorts.OK, ads_cohorts.UNCERTAIN, ads_cohorts.FAILING)
               and (today - began).days < COUNTRY_TEST_SETTLE_DAYS}

    def change(rule, add, remove, reason, evidence):
        return {"type": A.LOCATIONS,
                "params": {"campaign_id": campaign_id, "add": sorted(add), "rule": rule,
                           "remove": sorted((live[g] for g in remove), key=lambda x: x["geo"]),
                           "names": {str(g): country_names.get(g, str(g)) for g in set(add) | set(remove)}},
                "reason": reason, "evidence": evidence}

    out = []
    total = sum(week_spend.values())
    crowding = sorted((g for g in waiting if total > 0 and week_spend.get(g, 0) / total > COUNTRY_TEST_MAX_SPEND_SHARE),
                      key=lambda g: -week_spend.get(g, 0))
    for g in crowding[:1]:
        out.append(change(A.LOC_CROWDED, [], [g],
                          "A country on test took too much of the budget before there were enough subscribers to "
                          "judge it, which starves the countries that are known to work.",
                          f"{country_names.get(g, g)} took {week_spend[g] / total:.0%} of the last 7 days' spend "
                          f"(limit {COUNTRY_TEST_MAX_SPEND_SHARE:.0%} for a country still on test)."))
    if not by_country or by_country.get("coverage", 0) < COUNTRY_MIN_COVERAGE:
        return out
    gone = {g for a in out for g in (x["geo"] for x in a["params"]["remove"])}
    failing = sorted((g for g in live if g not in gone and confirmed_failing(countries.get(g))),
                     key=lambda g: countries[g]["quality_ratio"] or 0)
    for g in failing:
        if len(live) - len(gone) <= 1:
            break
        gone.add(g)
        out.append(change(A.LOC_DROP, [], [g],
                          f"Subscribers from {country_names.get(g, g)} open at {countries[g]['quality_ratio']:.0%} of "
                          f"the organic rate, under the floor of {ads_cohorts.QUALITY_FLOOR:.0%}.",
                          _eval_line(countries[g])))
    if out or not tests_on or waiting or not reading or reading["verdict"] != ads_cohorts.OK:
        return out
    barred = set(live) | set(tested) | dropped_countries(ledger, campaign_id)
    fresh = [g for g in cfg.get("candidate_countries") or [] if g not in barred][:A.LIMITS["country_tests_at_once"]]
    if fresh:
        out.append(change(A.LOC_TEST, fresh, [],
                          "A test: the campaign's subscribers pass the quality floor, every tag now names the "
                          "country of the click, and nothing else is waiting to be judged. Each new country is kept "
                          "only if its own subscribers open; it is dropped if they fail the floor, or if it takes over "
                          f"{COUNTRY_TEST_MAX_SPEND_SHARE:.0%} of the spend before I can tell.",
                          _eval_line(reading)))
    return out


# ---------- the tracking tag ----------

def tracking_plan(campaign_id: int, cfg: dict, asset_groups: list, ledger: list, today: date) -> list:
    """Complete the tag of every enabled asset group whose landing URL still carries the bare campaign
    tag, so each sign-up records the place, the device and the asset group of its click. Skipped for
    an asset group whose tag the agent changed in the last 90 days (including one it took back)."""
    out = []
    since = today - timedelta(days=A.LIMITS["tracking_days_between_changes"] - 1)
    for g in asset_groups:
        urls = list(g.get("final_urls") or [])
        new = A.tagged_url(urls[0], cfg["tag"]) if len(urls) == 1 else None
        if not new or new == urls[0] or any(A._when(e) >= since for e in A.tracking_changes(ledger, g["id"])):
            continue
        out.append({"type": A.TRACKING,
                    "params": {"campaign_id": campaign_id, "asset_group_id": g["id"], "old_url": urls[0], "new_url": new},
                    "reason": ("beehiiv stores no country, so a campaign could only be judged as a whole. With the "
                               "place, the device and the asset group of each click written into the tag, I can "
                               "read who opens country by country, and drop or test countries on that."),
                    "evidence": (f"Same landing page, same tag name ({cfg['tag']}): Google now adds three parts "
                                 "after it for each click. I watch the sign-ups for ten days and put the old "
                                 "URL back if they stop reaching the list.")})
    return out


def review_note(asset_groups: list, ledger: list, today: date) -> str | None:
    """Changing a landing URL sends the asset group through Google's review. Say so when it is still
    under review a day or more after the agent's own tag change (and for ten days at most): ads may
    not be showing meanwhile, and taking the URL back would only start another review."""
    for g in asset_groups:
        last = A.tracking_changes(list(ledger), g["id"])[-1:]
        age = (today - A._when(last[0])).days if last else None
        if age is not None and 1 <= age <= TAG_WATCH_TO and "ASSET_GROUP_UNDER_REVIEW" in (g.get("primary_status_reasons") or []):
            return (f"Google is still reviewing the asset group {age} day{'' if age == 1 else 's'} after I changed its "
                    "landing URL, and ads may not be showing meanwhile. A review normally ends within a day; if it "
                    "does not, the asset group's status in Google Ads says what Google is waiting for.")
    return None


def tag_fill_note(name: str, fill: dict | None, days_since_change: int | None) -> str | None:
    """Say so plainly when the tag was completed over a week ago and Google still writes the place into
    under half the clicks: until that works no country can be judged, and nobody else would notice.
    fill = ads_data.tag_fill over the last 7 days; days_since_change = age of the agent's tag change."""
    if not fill or days_since_change is None or days_since_change <= TAG_FILL_SETTLE_DAYS:
        return None
    if fill["clicks"] < TAG_FILL_MIN_CLICKS or fill["with_place"] / fill["clicks"] >= TAG_FILL_MIN_SHARE:
        return None
    return (f"{name}: the tag was completed {days_since_change} days ago, but Google wrote the place of the click "
            f"into it for only {fill['with_place']:,} of the last 7 days' {fill['clicks']:,} clicks. Until that works "
            "I cannot judge countries one by one, so I keep judging the campaign as a whole. Worth a look at the "
            "asset group's final URL in Google Ads.")


def tag_broken(entry: dict, emails_by_day: dict, tagged_by_day: dict, today: date) -> dict | None:
    """Take a tag change back when sign-ups stopped reaching the list under the campaign's tag: from
    the day after the change, Google counted at least TAG_WATCH_MIN_SIGNUPS and beehiiv holds none.
    entry = the tag change in the ledger; tagged_by_day {sign-up day: new subscribers with the tag}."""
    age = (today - A._when(entry)).days
    if entry["params"].get("rule") == A.TAG_REVERT or not (TAG_WATCH_FROM <= age <= TAG_WATCH_TO):
        return None
    days = [A._when(entry) + timedelta(days=i) for i in range(1, age)]
    counted = sum(emails_by_day.get(d, 0) for d in days)
    arrived = sum(tagged_by_day.get(d, 0) for d in days)
    if counted < TAG_WATCH_MIN_SIGNUPS or arrived > 0:
        return None
    p = entry["params"]
    return {"type": A.TRACKING,
            "params": {"campaign_id": p["campaign_id"], "asset_group_id": p["asset_group_id"],
                       "old_url": p["new_url"], "new_url": p["old_url"], "rule": A.TAG_REVERT},
            "reason": ("Since the tag change, sign-ups counted by Google no longer arrive in beehiiv under the "
                       "campaign's tag, so I cannot tell what the campaign buys. The old URL is back."),
            "evidence": (f"{days[0]} to {days[-1]}: {counted:.0f} sign-ups counted by Google, 0 new subscribers "
                         "with the tag in beehiiv.")}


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


def cap_guard(all_campaigns: list, managed: set, cap: float) -> tuple:
    """(actions, notes). Igor's hard rule: the account is never budgeted above `cap` a day. When the
    enabled campaigns add up to more (someone raised a budget or switched a campaign on), the managed
    ones are cut at once, in proportion to what they can give, down to the minimum budget if need be.
    A campaign that is not listed in ads_config.py is not touched: the note says what is left over."""
    enabled = [c for c in all_campaigns if c["status"] == "ENABLED"]
    total = sum(c["budget"] for c in enabled)
    over = total - cap
    if over <= 0.005:
        return [], []
    floor = A.LIMITS["budget_min"]
    mine = [c for c in enabled if c["id"] in managed and c.get("budget_id") and not c.get("budget_shared")]
    room = {c["id"]: max(c["budget"] - floor, 0.0) for c in mine}
    share = min(over / sum(room.values()), 1.0) if sum(room.values()) > 0 else 0.0
    actions, cut = [], 0.0
    for c in mine:
        give = round(room[c["id"]] * share + 0.004, 2)   # rounded up, so the total lands inside the cap
        give = min(give, room[c["id"]])
        if give < 0.01:
            continue
        cut += give
        actions.append({"type": A.BUDGET,
                        "params": {"campaign_id": c["id"], "budget_id": c["budget_id"], "old": c["budget"],
                                   "new": round(c["budget"] - give, 2), "rule": A.BUDGET_CAP_RULE},
                        "reason": f"The account was budgeted above the hard limit of ${cap:.2f} a day.",
                        "evidence": f"Enabled campaigns added up to ${total:.2f} a day."})
    notes = []
    if total - cut > cap + 0.005:
        others = ", ".join(f"{c['name']} (${c['budget']:.2f})" for c in enabled if c["id"] not in managed)
        notes.append(f"The account is still budgeted at ${total - cut:.2f} a day, above the ${cap:.2f} limit, "
                     f"after I cut the campaigns I manage as far as they go. The rest is: {others or 'shared budgets'}. "
                     "I do not touch a campaign that is not listed in ads_config.py: pause it, lower it, or list it.")
    return actions, notes


def budget_plan(evals: dict, campaigns: dict, cap: float, handled=(), account_total: float | None = None) -> tuple:
    """(actions, notes). Budget follows who opens, inside the cap.

    Between campaigns: money moves from a campaign whose subscribers fail the quality floor, or whose
    readers cost at least 25% more than the best campaign's, to the campaign with the cheapest readers
    that passes the floor. When no campaign passes, a failing one is cut by a step instead (there is
    nowhere better to send its money), and it climbs back by a step once it passes again, Google
    reports it limited by budget and the account is under the cap.

    evals {campaign_id: ads_cohorts.evaluate(...)}; campaigns {id: {name, status, budget, budget_id,
    budget_shared, constrained}} for the managed campaigns; handled = campaigns whose failing reading
    this run already answered with a country change (no second move on top); account_total = daily
    budgets of every enabled campaign of the account (default: the managed ones)."""
    notes, actions = [], []
    live = {cid: c for cid, c in campaigns.items()
            if c["status"] == "ENABLED" and not c.get("budget_shared") and cid in evals}
    passing = {cid: evals[cid] for cid in live
               if evals[cid]["verdict"] == ads_cohorts.OK and evals[cid]["cost_per_reader"]}
    failing = [cid for cid in live if evals[cid]["verdict"] == ads_cohorts.FAILING]
    step = A.LIMITS["budget_max_step"]
    if not passing:
        for cid in failing:
            old = live[cid]["budget"]
            new = round(max(old * (1 - step), A.LIMITS["budget_min"]), 2)
            if cid in handled or old - new < 0.5:
                continue
            actions.append({"type": A.BUDGET,
                            "params": {"campaign_id": cid, "budget_id": live[cid]["budget_id"], "old": old, "new": new},
                            "reason": ("Its subscribers fail the quality floor in the countries it is meant for, and "
                                       "no other campaign passes it, so there is nowhere better to send this money. "
                                       "I spend less on people who do not open; the budget climbs back the same way "
                                       "once the reading passes."),
                            "evidence": _eval_line(evals[cid])})
        return actions, notes
    best = min(passing, key=lambda cid: passing[cid]["cost_per_reader"])
    best_cost = passing[best]["cost_per_reader"]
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
    total = sum(c["budget"] for c in live.values()) if account_total is None else account_total
    growers = [cid for cid in passing if live[cid].get("constrained")]
    if not actions and growers and cap - total >= 0.5:
        cid = min(growers, key=lambda c: passing[c]["cost_per_reader"])
        old = live[cid]["budget"]
        new = round(min(old * (1 + step), old + cap - total), 2)
        if new - old >= 0.5:
            actions.append({"type": A.BUDGET,
                            "params": {"campaign_id": cid, "budget_id": live[cid]["budget_id"], "old": old, "new": new},
                            "reason": (f"Its subscribers pass the quality floor, Google reports it limited by its "
                                       f"budget, and the account is under the ${cap:.2f} a day limit."),
                            "evidence": _eval_line(evals[cid])})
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

def weakest_assets(campaign_id: int, assets: list, window: str = "in 30 days") -> list:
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
                                 f"{window} ({1000 * rate(worst):.2f} per 1,000) where the median rate would "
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
