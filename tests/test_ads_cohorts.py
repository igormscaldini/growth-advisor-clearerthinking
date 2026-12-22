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


def synthetic(ad_factor: float, seed: int = 7) -> tuple:
    """Twenty sign-up days shaped like the real list. Older sign-ups have received more emails, the
    open probability differs by sign-up day (0.20 rising to 0.39), and the ad cohort is concentrated
    on the LATER days (10 a day, then 50 a day), so a pooled comparison is biased and only the
    day-standardised one is fair. Each ad subscriber opens with `ad_factor` times the organic
    probability of the same day. About 5% of records on both sides are invalid addresses."""
    rng = random.Random(seed)
    rows, spend = [], {}

    def person(day, i, ad):
        emails = 1 + (DAYS - i) // 3
        p = (0.20 + 0.01 * i) * (ad_factor if ad else 1.0)
        if rng.random() < 0.05:
            return sub(day, 0, 0, ad=ad, status="invalid", hour=rng.randrange(1, 23))
        opens = sum(1 for _ in range(emails) if rng.random() < p)
        return sub(day, emails, opens, ad=ad, hour=rng.randrange(1, 23))

    for i in range(DAYS):
        day = FIRST + timedelta(days=i)
        spend[day] = 50.0
        rows += [person(day, i, False) for _ in range(60)]
        rows += [person(day, i, True) for _ in range(10 if i < DAYS // 2 else 50)]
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
