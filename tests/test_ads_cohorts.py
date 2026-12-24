"""ads_cohorts: who an ad campaign added to the list and whether they open.

Three layers, as the project's data rules ask: tiny cases worked out by hand, two realistic synthetic
lists whose answer is known by construction (a null one and a positive one), and the independent
`simple_check` compared with the main reading on both.
"""
import random
from datetime import date, datetime, timedelta

import pytest

import ads_cohorts as C

TAG = "rationality_test_pmax"
TOOLS_FIELD = "Tools Tried (Pipe-Separated)"
MEDIA_FIELD = "UTM Media (Comma-Separated)"
_ids = iter(range(1, 10**9))


def sub(day: date, received: int = 0, opened: int = 0, *, ad: bool = False, status: str = "active",
        tool: str = "Rationality Test", channel: str = "api", hour: int = 12, tag: str = TAG) -> dict:
    """One slimmed beehiiv record that signed up on `day` of the account clock (US Eastern)."""
    created = int(datetime(day.year, day.month, day.day, hour, tzinfo=C.ACCOUNT_TZ).timestamp())
    cf = {TOOLS_FIELD: tool} if tool else {}
    if ad:
        cf[C.CAMPAIGNS_FIELD] = tag
        cf[MEDIA_FIELD] = "cpc"
    return {"id": f"sub_{next(_ids)}", "status": status, "created": created, "utm_channel": channel,
            "utm_source": "google" if ad else "direct", "utm_medium": "cpc" if ad else "",
            "utm_campaign": "", "st": [received, received, opened, 0], "cf": cf}


D1, D2, D3 = date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)


# ---------- reading one record ----------

def test_first_campaign_tag_is_the_first_listed_visit():
    row = sub(D1)
    row["cf"][C.CAMPAIGNS_FIELD] = "Rationality_Test_PMAX, welcome_email"
    assert C.first_campaign_tag(row) == "rationality_test_pmax"


def test_first_campaign_tag_skips_an_empty_leading_entry_and_falls_back_to_beehiiv():
    row = sub(D1)
    row["cf"][C.CAMPAIGNS_FIELD] = ",upt_pmax"
    assert C.first_campaign_tag(row) == "upt_pmax"
    plain = sub(D1)
    plain["utm_campaign"] = "Spring_Push"
    assert C.first_campaign_tag(plain) == "spring_push"
    unset = sub(D1)
    unset["utm_campaign"] = "(not set)"
    assert C.first_campaign_tag(unset) == ""


def test_parse_tag_by_hand():
    full = C.parse_tag("rationality_test_pmax__1023191__m__6627175966")
    assert full == {"tag": "rationality_test_pmax", "geo": 1023191, "device": "m", "asset_group": 6627175966}
    bare = {"tag": "rationality_test_pmax", "geo": None, "device": None, "asset_group": None}
    assert C.parse_tag("rationality_test_pmax") == bare                      # every tag before 2026-12-24
    # Google left the place empty, or did not fill the tag in at all: the campaign is still known.
    assert C.parse_tag("rationality_test_pmax____c__6627175966") == {**bare, "device": "c", "asset_group": 6627175966}
    assert C.parse_tag("rationality_test_pmax__{loc_physical_ms}__{device}__{assetgroupid}") == bare
    assert C.parse_tag("rationality_test_pmax__1023191") == {**bare, "geo": 1023191}
    assert C.parse_tag("rationality_test_pmax__1023191__x__12__extra") == {**bare, "geo": 1023191, "asset_group": 12}
    assert C.parse_tag("") == {"tag": "", "geo": None, "device": None, "asset_group": None}
    assert C.parse_tag(None)["tag"] == ""
    assert C.parse_tag("spring_push")["tag"] == "spring_push"                # a single underscore is not a separator


def test_a_full_tag_still_belongs_to_its_campaign():
    row = sub(D1, ad=True, tag=f"{TAG}__1023191__m__6627175966")
    assert C.first_campaign_tag(row) == TAG and C.group_of(row, {TAG}) == TAG
    assert C.first_tag_parts(row) == {"tag": TAG, "geo": 1023191, "device": "m", "asset_group": 6627175966}
    later = sub(D1, ad=True, tag=f"{TAG}__1023191__m__6627175966, welcome_email__1__c__2")
    assert C.first_tag_parts(later)["geo"] == 1023191                        # the visit that created the subscriber
    native = sub(D1)
    native["utm_campaign"] = f"{TAG}__21137__T__6627175966"
    assert C.first_tag_parts(native) == {"tag": TAG, "geo": 21137, "device": "t", "asset_group": 6627175966}
    assert C.first_tag_parts(sub(D1)) == {"tag": "", "geo": None, "device": None, "asset_group": None}


def test_signup_day_uses_the_ads_account_clock_not_utc():
    row = sub(D1)
    row["created"] = int(datetime(2026, 12, 1, 3, 0, tzinfo=C.timezone.utc).timestamp())  # 22:00 on Nov 30 in New York
    assert C.signup_day(row) == date(2026, 11, 30)


def test_group_of_tells_ad_organic_and_neither_apart():
    assert C.group_of(sub(D1, ad=True), {TAG}) == TAG
    assert C.group_of(sub(D1), {TAG}) == C.ORGANIC
    assert C.group_of(sub(D1, tool="Who Attracts You"), {TAG}) is None      # the viral study is not the baseline
    assert C.group_of(sub(D1, tool=""), {TAG}) is None                      # a form sign-up, no tool
    assert C.group_of(sub(D1, ad=True, tag="upt_pmax"), {TAG}) is None      # another campaign's ad


def test_cohort_stats_by_hand():
    rows = [sub(D1, 4, 2), sub(D1, 0, 0), sub(D1, 2, 0, status="inactive"), sub(D1, 0, 0, status="invalid")]
    s = C.cohort_stats(rows)
    assert (s["records"], s["subscribers"], s["reached"]) == (4, 3, 2)
    assert s["invalid_share"] == pytest.approx(0.25)
    assert (s["emails_received"], s["emails_opened"]) == (6, 2)
    assert s["open_rate"] == pytest.approx(1 / 3)
    assert s["opened_any_share"] == pytest.approx(0.5)


def test_cohort_stats_of_nothing_is_all_zero():
    s = C.cohort_stats([])
    assert (s["records"], s["subscribers"], s["reached"], s["open_rate"], s["invalid_share"]) == (0, 0, 0, 0.0, 0.0)


# ---------- the standardised ratio, by hand ----------

def by_hand_rows():
    """Day 1: organic opens 40 of 100, the ad cohort 2 of 10. Day 2: organic 20 of 100, ads 3 of 30.
    Ad rate 5/40 = 0.125. Organic with the ad cohort's day mix: (10*0.4 + 30*0.2)/40 = 0.25.
    Ratio 0.5. (Pooled organic is 60/200 = 0.30, which would give the wrong 0.417.)"""
    ad = [sub(D1, 10, 2, ad=True), sub(D2, 30, 3, ad=True)]
    base = [sub(D1, 100, 40), sub(D2, 100, 20)]
    return ad, base


def test_standardized_ratio_by_hand():
    ad, base = by_hand_rows()
    r = C.standardized_ratio(ad, base)
    assert r["rate"] == pytest.approx(0.125)
    assert r["expected_rate"] == pytest.approx(0.25)
    assert r["ratio"] == pytest.approx(0.5)
    assert (r["days"], r["emails"]) == (2, 40)


def test_standardized_ratio_leaves_out_days_with_a_thin_baseline():
    ad, base = by_hand_rows()
    ad.append(sub(D3, 20, 20, ad=True))   # a day on which organic sign-ups received only 10 emails
    base.append(sub(D3, 10, 1))
    r = C.standardized_ratio(ad, base)
    assert r["ratio"] == pytest.approx(0.5)
    assert (r["days"], r["emails"]) == (2, 40)


def test_standardized_ratio_without_a_baseline_has_no_ratio():
    assert C.standardized_ratio([sub(D1, 10, 2, ad=True)], [])["ratio"] is None


def test_unreached_and_invalid_records_do_not_enter_the_ratio():
    ad, base = by_hand_rows()
    ad += [sub(D1, 0, 0, ad=True), sub(D1, 50, 50, ad=True, status="invalid")]
    assert C.standardized_ratio(ad, base)["ratio"] == pytest.approx(0.5)


# ---------- verdicts ----------

def stats(reached=200, invalid_share=0.03):
    return {"reached": reached, "invalid_share": invalid_share}


@pytest.mark.parametrize("ad, base, interval, expected", [
    (stats(), stats(), (0.20, 0.45), C.FAILING),            # the whole range is under the floor
    (stats(), stats(), (0.50, 0.90), C.OK),                 # the whole range is at or above it
    (stats(), stats(), (0.40, 0.60), C.UNCERTAIN),          # straddles the floor: no money moves
    (stats(reached=149), stats(), (0.20, 0.45), C.TOO_SMALL),
    (stats(), stats(reached=149), (0.20, 0.45), C.TOO_SMALL),
    (stats(), stats(), None, C.TOO_SMALL),
    (stats(invalid_share=0.09), stats(), (0.80, 1.10), C.FAILING),   # junk addresses fail it alone
])
def test_verdict(ad, base, interval, expected):
    assert C.verdict(ad, base, interval) == expected


def test_bootstrap_needs_both_sides_and_is_repeatable():
    ad, base = by_hand_rows()
    assert C.bootstrap_ratio_interval([], base) is None
    assert C.bootstrap_ratio_interval(ad, []) is None
    many_ad = [sub(D1, 4, 1, ad=True) for _ in range(60)]
    many_base = [sub(D1, 4, 1) for _ in range(60)]
    first = C.bootstrap_ratio_interval(many_ad, many_base)
    assert first == C.bootstrap_ratio_interval(many_ad, many_base)
    assert first == pytest.approx((1.0, 1.0))   # every person identical: no spread at all


# ---------- one campaign over one window, by hand ----------

def test_evaluate_by_hand():
    """Three ad subscribers and one invalid record over two days that cost $60 (a third day's $100
    is outside the window). Open rate 5 of 20 = 0.25, so 3 subscribers are worth 0.75 expected opens
    per edition: $80 per reader, $20 per new subscriber, 1.5 new subscribers a day."""
    rows = [sub(D1, 10, 5, ad=True), sub(D1, 10, 0, ad=True), sub(D2, 0, 0, ad=True),
            sub(D2, 0, 0, ad=True, status="invalid"),
            sub(D1, 100, 40), sub(D2, 100, 20),
            sub(D3, 10, 10, ad=True)]   # signed up after the window
    e = C.evaluate(rows, TAG, {D1: 30.0, D2: 30.0, D3: 100.0}, D1, D2)
    assert e["spend"] == 60.0
    assert (e["ad"]["records"], e["ad"]["subscribers"], e["ad"]["reached"]) == (4, 3, 2)
    assert e["ad"]["open_rate"] == pytest.approx(0.25)
    assert e["cost_per_new_subscriber"] == pytest.approx(20.0)
    assert e["cost_per_reader"] == pytest.approx(80.0)
    assert e["new_per_day"] == pytest.approx(1.5)
    assert e["quality_ratio"] == pytest.approx(0.25 / 0.4)   # both reached ad subscribers signed up on day 1
    assert e["verdict"] == C.TOO_SMALL                       # two people prove nothing


# ---------- the same reading country by country, by hand ----------

GROUP = 6627175966
NEW_YORK, CALIFORNIA, LONDON, NOWHERE = 1023191, 21137, 1006886, 9999999     # places as Google's tag names them
USA, UK = 2840, 2826
COUNTRY_OF = {NEW_YORK: USA, CALIFORNIA: USA, LONDON: UK}


def from_place(place, day, received=0, opened=0, device="m", **kw):
    return sub(day, received, opened, ad=True, tag=f"{TAG}__{place}__{device}__{GROUP}", **kw)


def country_rows():
    """Organic opens 40 of 100 on day 1 and 20 of 100 on day 2.
    United States: one subscriber from New York on day 1 (4 of 10 opened), one from California on day 2
    (2 of 10): rate 6/20 = 0.30, organic with the same day mix (10*0.4 + 10*0.2)/20 = 0.30, ratio 1.0.
    $30 spent there: $15 per subscriber, 2 * 0.30 = 0.6 expected readers, $50 per reader.
    United Kingdom: one subscriber from London on day 1 (2 of 20): rate 0.10 against 0.40, ratio 0.25.
    $8 spent there: $8 per subscriber, 0.1 expected readers, $80 per reader.
    Not located: one subscriber whose tag predates the change, one from a place in no known country.
    Not counted at all: an invalid address from New York, a New York sign-up after the window."""
    return [from_place(NEW_YORK, D1, 10, 4), from_place(CALIFORNIA, D2, 10, 2, device="c"),
            from_place(LONDON, D1, 20, 2),
            sub(D1, 10, 10, ad=True), from_place(NOWHERE, D1, 10, 0),
            from_place(NEW_YORK, D1, 50, 50, status="invalid"), from_place(NEW_YORK, D3, 10, 10),
            sub(D1, 100, 40), sub(D2, 100, 20)]


def test_country_readings_by_hand():
    found = C.country_readings(country_rows(), TAG, D1, D2, COUNTRY_OF, {USA: 30.0, UK: 8.0, 2356: 99.0})
    assert (found["tagged"], found["located"]) == (5, 3)
    assert found["coverage"] == pytest.approx(0.6)
    assert sorted(found["countries"]) == [UK, USA]
    usa, uk = found["countries"][USA], found["countries"][UK]
    assert (usa["ad"]["subscribers"], usa["spend"]) == (2, 30.0)
    assert usa["ad"]["open_rate"] == pytest.approx(0.30)
    assert usa["quality_ratio"] == pytest.approx(1.0)
    assert usa["cost_per_new_subscriber"] == pytest.approx(15.0)
    assert usa["cost_per_reader"] == pytest.approx(50.0)
    assert (uk["ad"]["subscribers"], uk["spend"]) == (1, 8.0)
    assert uk["quality_ratio"] == pytest.approx(0.25)
    assert uk["cost_per_new_subscriber"] == pytest.approx(8.0)
    assert uk["cost_per_reader"] == pytest.approx(80.0)
    # A handful of people is no verdict, and the resampling is skipped for them.
    assert usa["verdict"] == uk["verdict"] == C.TOO_SMALL
    assert usa["ratio_interval"] is None and uk["ratio_interval"] is None
    assert usa["organic"]["subscribers"] == uk["organic"]["subscribers"] == 2      # the organic side is everyone
    # The independent count per country: both US subscribers opened something, and so did the UK one
    # and both organic ones, so every share is 1.0 and so is the ratio (it only counts "opened anything").
    assert (usa["simple_check"]["ad_people"], uk["simple_check"]["ad_people"]) == (2, 1)
    assert usa["simple_check"]["ratio"] == pytest.approx(1.0)


def test_simple_check_can_be_narrowed_to_the_places_of_one_country():
    """New York: one opened, one did not. London: neither opened. Organic: one of two opened.
    US share 1/2 against organic 1/2 = ratio 1.0; UK 0/2 = ratio 0.0; whole campaign 1/5 against 1/2 = 0.4
    (the fifth is a subscriber whose old tag names no place)."""
    rows = [from_place(NEW_YORK, D1, 5, 2), from_place(NEW_YORK, D1, 5, 0),
            from_place(LONDON, D1, 5, 0), from_place(LONDON, D2, 5, 0), sub(D1, 5, 0, ad=True),
            sub(D1, 5, 1), sub(D2, 5, 0)]
    assert C.simple_check(rows, TAG, D1, D2, places={NEW_YORK, CALIFORNIA})["ratio"] == pytest.approx(1.0)
    uk = C.simple_check(rows, TAG, D1, D2, places={LONDON})
    assert (uk["ad_people"], uk["ratio"]) == (2, 0.0)
    assert C.simple_check(rows, TAG, D1, D2)["ratio"] == pytest.approx(0.4)
    assert C.simple_check(rows, TAG, D1, D2, places=set())["ad_people"] == 0


def test_the_campaign_as_a_whole_counts_old_and_new_tags_alike():
    """The five subscribers of the window, whatever their tag says after the campaign's name: 12 opens
    on 60 emails. Changing the tag must not make the campaign look like it stopped."""
    e = C.evaluate(country_rows(), TAG, {D1: 20.0, D2: 18.0}, D1, D2)
    assert (e["ad"]["records"], e["ad"]["subscribers"]) == (6, 5)
    assert e["ad"]["open_rate"] == pytest.approx(18 / 60)
    assert C.simple_check(country_rows(), TAG, D1, D2)["ad_opened_any"] == pytest.approx(4 / 5)


def test_country_readings_without_a_single_place():
    rows = [sub(D1, 10, 5, ad=True), sub(D1, 100, 40)]
    assert C.country_readings(rows, TAG, D1, D2, COUNTRY_OF, {}) == {
        "tagged": 1, "located": 0, "coverage": 0.0, "countries": {}}
    assert C.country_readings([], TAG, D1, D2, COUNTRY_OF, {})["coverage"] == 0.0


def test_evaluate_with_no_ad_subscribers_has_no_costs():
    e = C.evaluate([sub(D1, 10, 5)], TAG, {D1: 30.0}, D1, D2)
    assert e["cost_per_new_subscriber"] is None and e["cost_per_reader"] is None
    assert e["verdict"] == C.TOO_SMALL


def test_unreached_by_hand():
    rows = [sub(D1, 0), sub(D1, 0, ad=True), sub(D2, 0), sub(D2, 3, 1),
            sub(D1, 0, status="invalid"),   # never a subscriber
            sub(D3, 0)]                     # outside the window
    u = C.unreached(rows, D1, D2)
    assert (u["people"], u["unreached"]) == (4, 3)
    assert u["share"] == pytest.approx(0.75)
    assert C.unreached([], D1, D2)["share"] is None


def test_simple_check_by_hand():
    """Ads: 4 people were sent an email, 1 opened. Organic: 4 were sent one, 2 opened. Ratio 0.5."""
    rows = [sub(D1, 3, 1, ad=True), sub(D1, 3, 0, ad=True), sub(D2, 1, 0, ad=True), sub(D2, 1, 0, ad=True),
            sub(D1, 0, 0, ad=True),                       # sent nothing yet: not counted
            sub(D1, 2, 2), sub(D1, 2, 1), sub(D2, 2, 0), sub(D2, 2, 0),
            sub(D1, 5, 5, tool="Who Attracts You"),       # the study is not the baseline
            sub(D1, 5, 5, status="invalid"),
            sub(D3, 5, 5)]                                # outside the window
    paid_other = sub(D1, 5, 5)
    paid_other["cf"][MEDIA_FIELD] = "cpc"                 # another campaign's ad click: not organic
    s = C.simple_check(rows + [paid_other], TAG, D1, D2)
    assert (s["ad_people"], s["organic_people"]) == (4, 4)
    assert s["ad_opened_any"] == pytest.approx(0.25)
    assert s["organic_opened_any"] == pytest.approx(0.5)
    assert s["ratio"] == pytest.approx(0.5)


# ---------- realistic synthetic lists whose answer is known by construction ----------

FIRST = date(2026, 11, 1)
DAYS = 20


def synthetic(ad_factor: float, seed: int = 7, places: tuple = ()) -> tuple:
    """Twenty sign-up days shaped like the real list. Older sign-ups have received more emails, the
    open probability differs by sign-up day (0.20 rising to 0.39), and the ad cohort is concentrated
    on the LATER days (10 a day, then 50 a day), so a pooled comparison is biased and only the
    day-standardised one is fair. Each ad subscriber opens with `ad_factor` times the organic
    probability of the same day. About 5% of records on both sides are invalid addresses.

    `places` = ((place id, factor), ...): the ad subscribers then take these places in turn, each
    written into the tag as Google does, and open with that place's factor times `ad_factor`."""
    rng = random.Random(seed)
    rows, spend = [], {}

    def person(day, i, ad, n=0):
        emails = 1 + (DAYS - i) // 3
        place, factor = places[n % len(places)] if (ad and places) else (None, 1.0)
        tag = f"{TAG}__{place}__m__{GROUP}" if place else TAG
        p = (0.20 + 0.01 * i) * (ad_factor * factor if ad else 1.0)
        if rng.random() < 0.05:
            return sub(day, 0, 0, ad=ad, status="invalid", hour=rng.randrange(1, 23), tag=tag)
        opens = sum(1 for _ in range(emails) if rng.random() < p)
        return sub(day, emails, opens, ad=ad, hour=rng.randrange(1, 23), tag=tag)

    for i in range(DAYS):
        day = FIRST + timedelta(days=i)
        spend[day] = 50.0
        rows += [person(day, i, False) for _ in range(60)]
        rows += [person(day, i, True, n) for n in range(10 if i < DAYS // 2 else 50)]
        rows += [sub(day, 5, 3, tool="Who Attracts You") for _ in range(20)]   # noise that must be ignored
    rng.shuffle(rows)
    return rows, spend


def test_null_list_reads_as_equal_to_organic():
    rows, spend = synthetic(ad_factor=1.0)
    e = C.evaluate(rows, TAG, spend, FIRST, FIRST + timedelta(days=DAYS - 1))
    low, high = e["ratio_interval"]
    assert 0.9 < e["quality_ratio"] < 1.1
    assert low <= 1.0 <= high
    assert e["verdict"] == C.OK
    assert e["spend"] == 1000.0
    # The independent reading agrees.
    s = C.simple_check(rows, TAG, FIRST, FIRST + timedelta(days=DAYS - 1))
    assert s["ratio"] > 0.75


def test_pooled_comparison_would_have_been_wrong_on_the_null_list():
    """Why the ratio is standardised by sign-up day: the same null list, compared the naive way,
    shows a difference that is only the two groups' different sign-up days. By construction the
    pooled rates are 0.304 (ads) and 0.268 (organic) in expectation, a false ratio of 1.13."""
    rows, _ = synthetic(ad_factor=1.0)
    ad = C.cohort_stats([r for r in rows if C.group_of(r, {TAG}) == TAG])
    organic = C.cohort_stats([r for r in rows if C.group_of(r, {TAG}) == C.ORGANIC])
    pooled = ad["open_rate"] / organic["open_rate"]
    fair = C.standardized_ratio([r for r in rows if C.group_of(r, {TAG}) == TAG],
                                [r for r in rows if C.group_of(r, {TAG}) == C.ORGANIC])["ratio"]
    assert pooled > 1.05
    assert abs(fair - 1.0) < abs(pooled - 1.0)


def test_positive_list_fails_the_quality_floor():
    rows, spend = synthetic(ad_factor=0.3)
    e = C.evaluate(rows, TAG, spend, FIRST, FIRST + timedelta(days=DAYS - 1))
    low, high = e["ratio_interval"]
    assert 0.24 < e["quality_ratio"] < 0.36
    assert high < C.QUALITY_FLOOR
    assert e["verdict"] == C.FAILING
    assert 0.03 < e["ad"]["invalid_share"] < 0.08
    # The independent reading points the same way: far fewer ad subscribers opened anything.
    s = C.simple_check(rows, TAG, FIRST, FIRST + timedelta(days=DAYS - 1))
    assert s["ratio"] < 0.6
    # Cheap subscribers that do not open are expensive readers: same spend, same head count as the
    # null list, about three times the cost per reader.
    null_rows, null_spend = synthetic(ad_factor=1.0)
    null = C.evaluate(null_rows, TAG, null_spend, FIRST, FIRST + timedelta(days=DAYS - 1))
    assert e["cost_per_reader"] > 2.5 * null["cost_per_reader"]


# ---------- country by country, on lists whose answer is known by construction ----------

LAST = FIRST + timedelta(days=DAYS - 1)


def opened_any_by_place(rows) -> dict:
    """The simplest valid reading per place, written apart from ads_cohorts on purpose (it splits the
    raw field itself): of the people sent at least one email, the share who opened at least one.
    Key None = tool sign-ups without an ad."""
    counts = {}
    for r in rows:
        if r["status"] in ("invalid", "pending") or r["st"][0] == 0:
            continue
        listed = r["cf"].get(C.CAMPAIGNS_FIELD, "")
        if listed.startswith(TAG):
            key = int(listed.split("__")[1])
        elif r["cf"].get(TOOLS_FIELD) == "Rationality Test":
            key = None
        else:
            continue
        n, opened = counts.get(key, (0, 0))
        counts[key] = (n + 1, opened + (1 if r["st"][2] > 0 else 0))
    return {k: opened / n for k, (n, opened) in counts.items()}


def test_null_countries_both_read_as_equal_to_organic():
    """Two countries whose subscribers open exactly like organic sign-ups of the same days."""
    rows, _ = synthetic(ad_factor=1.0, places=((NEW_YORK, 1.0), (LONDON, 1.0)))
    found = C.country_readings(rows, TAG, FIRST, LAST, COUNTRY_OF, {USA: 600.0, UK: 400.0})
    assert found["coverage"] == 1.0 and found["tagged"] == found["located"]
    assert sum(e["ad"]["subscribers"] for e in found["countries"].values()) == found["tagged"]
    for e in found["countries"].values():
        low, high = e["ratio_interval"]
        assert 0.85 < e["quality_ratio"] < 1.15 and low <= 1.0 <= high
        assert e["verdict"] == C.OK
    # The independent recount agrees: all three groups open at about the same rate.
    simple = opened_any_by_place(rows)
    assert simple[NEW_YORK] / simple[None] > 0.8 and simple[LONDON] / simple[None] > 0.8


def test_a_country_that_does_not_open_fails_while_the_campaign_as_a_whole_does_not():
    """Half the ad subscribers (London) open at 0.3 times the organic rate, the other half exactly like
    organic. The whole campaign reads about (1.0 + 0.3) / 2 = 0.65, which is no failure, so only the
    country-by-country reading finds the half that is wasted money."""
    rows, spend = synthetic(ad_factor=1.0, places=((NEW_YORK, 1.0), (LONDON, 0.3)))
    whole = C.evaluate(rows, TAG, spend, FIRST, LAST)
    assert 0.55 < whole["quality_ratio"] < 0.75 and whole["verdict"] != C.FAILING
    found = C.country_readings(rows, TAG, FIRST, LAST, COUNTRY_OF, {USA: 500.0, UK: 500.0})
    usa, uk = found["countries"][USA], found["countries"][UK]
    assert 0.85 < usa["quality_ratio"] < 1.15 and usa["verdict"] == C.OK
    assert 0.2 < uk["quality_ratio"] < 0.4 and uk["ratio_interval"][1] < C.QUALITY_FLOOR
    assert uk["verdict"] == C.FAILING
    assert uk["cost_per_reader"] > 2.5 * usa["cost_per_reader"]             # same spend, same head count
    assert uk["simple_check"]["ratio"] < 0.6 < usa["simple_check"]["ratio"]  # the built-in second opinion agrees
    # The independent recount points the same way.
    simple = opened_any_by_place(rows)
    assert simple[LONDON] / simple[None] < 0.6 < simple[NEW_YORK] / simple[None]


def test_the_agent_drops_exactly_the_country_that_fails():
    import ads_actions as A
    import ads_rules as R

    rows, spend = synthetic(ad_factor=1.0, places=((NEW_YORK, 1.0), (LONDON, 0.3)))
    whole = C.evaluate(rows, TAG, spend, FIRST, LAST)
    found = C.country_readings(rows, TAG, FIRST, LAST, COUNTRY_OF, {USA: 500.0, UK: 500.0})
    live = [{"geo": USA, "resource_name": "a"}, {"geo": UK, "resource_name": "b"}]
    cfg = {"countries": [USA, UK], "candidate_countries": [2372], "tag": TAG}
    names = {USA: "United States", UK: "United Kingdom"}
    plan = R.country_plan(1, cfg, live, whole, found, {}, [], LAST + timedelta(days=8), names)
    assert [(a["params"]["rule"], a["params"]["remove"]) for a in plan] == [(A.LOC_DROP, [live[1]])]
    # On the null list nothing is dropped.
    rows, spend = synthetic(ad_factor=1.0, places=((NEW_YORK, 1.0), (LONDON, 1.0)))
    found = C.country_readings(rows, TAG, FIRST, LAST, COUNTRY_OF, {USA: 500.0, UK: 500.0})
    plan = R.country_plan(1, cfg, live, C.evaluate(rows, TAG, spend, FIRST, LAST), found, {}, [],
                          LAST + timedelta(days=8), names)
    assert [a["params"]["rule"] for a in plan] == [A.LOC_TEST]              # it passes: the next candidate goes on test
