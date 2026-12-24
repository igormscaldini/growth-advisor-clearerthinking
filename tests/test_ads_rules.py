"""ads_rules: the Google Ads agent's arithmetic decisions. Pure functions, hand-worked cases."""
from datetime import date, datetime, timedelta, timezone

import pytest

import ads_actions as A
import ads_cohorts
import ads_rules as R

TODAY = date(2026, 12, 21)   # a Monday
CID, OTHER = 111, 222


def days_back(first: int, last: int) -> list:
    return [TODAY - timedelta(days=i) for i in range(first, last + 1)]


# ---------- the daily watch ----------

def broken_campaign():
    """Three full days with $40 and 150 clicks each and no sign-up, after 14 days of 20 a day."""
    daily = {d: {"cost": 40.0, "clicks": 150} for d in days_back(1, 17)}
    emails = {d: 20 for d in days_back(4, 17)}
    return daily, emails


def test_no_signups_pauses_a_campaign_that_spends_into_a_broken_page():
    daily, emails = broken_campaign()
    action = R.no_signups(CID, daily, emails, 50.0, TODAY)
    assert action["type"] == A.PAUSE_CAMPAIGN
    assert action["params"] == {"campaign_id": CID, "rule": "no_signups"}
    assert "$120" in action["reason"] and "450 clicks" in action["reason"]
    assert "averaged 20 a day" in action["evidence"]


def test_no_signups_needs_every_condition():
    daily, emails = broken_campaign()
    assert R.no_signups(CID, daily, {**emails, TODAY - timedelta(days=2): 1}, 50.0, TODAY) is None   # one sign-up
    quiet = {d: {"cost": 40.0, "clicks": 20} for d in daily}
    assert R.no_signups(CID, quiet, emails, 50.0, TODAY) is None                                     # 60 clicks
    assert R.no_signups(CID, daily, emails, 100.0, TODAY) is None           # spent $120 of a $300 budget: barely running
    assert R.no_signups(CID, daily, {d: 4 for d in emails}, 50.0, TODAY) is None                     # it never converted much
    assert R.no_signups(CID, {}, {}, 50.0, TODAY) is None


def test_pacing_notes():
    calm = {d: {"cost": 50.0} for d in days_back(1, 7)}
    assert R.pacing_notes(calm, 50.0, TODAY) == []
    spike = {**calm, TODAY - timedelta(days=1): {"cost": 101.0}}
    assert len(R.pacing_notes(spike, 50.0, TODAY)) == 1 and "twice" in R.pacing_notes(spike, 50.0, TODAY)[0]
    hot = {d: {"cost": 61.0} for d in days_back(1, 7)}                      # $427 against 120% of $350 = $420
    assert any("120%" in n for n in R.pacing_notes(hot, 50.0, TODAY))
    assert R.pacing_notes(hot, 0, TODAY) == []


def test_a_campaign_that_almost_stops_showing_ads_is_reported_the_day_it_starts():
    """Budget $50. Two days ago it spent $48, yesterday $3.20 (6% of the budget)."""
    daily = {TODAY - timedelta(days=2): {"cost": 48.0}, TODAY - timedelta(days=1): {"cost": 3.2}}
    note = R.serving_note(daily, 50.0, TODAY, ["BUDGET_CONSTRAINED", "ASSET_GROUP_UNDER_REVIEW", "BUDGET_CONSTRAINED"])
    assert note == ("Yesterday it spent $3.20 of its $50.00 daily budget ($48.00 the day before): it has almost "
                    "stopped showing ads. Google's status for it: budget constrained, asset group under review.")
    assert R.serving_note({**daily, TODAY - timedelta(days=1): {"cost": 5.0}}, 50.0, TODAY) is None   # 10%: still running
    # The second quiet day is not news for the daily watch, but every weekly report says it.
    second = {TODAY - timedelta(days=2): {"cost": 3.0}, TODAY - timedelta(days=1): {"cost": 0.0}}
    assert R.serving_note(second, 50.0, TODAY) is None
    assert "none given" in R.serving_note(second, 50.0, TODAY, always=True)
    assert "$0.00 of its $50.00" in R.serving_note({}, 50.0, TODAY, always=True)   # no row at all is no spend
    assert R.serving_note(daily, 0, TODAY) is None


# ---------- countries ----------

NAMES = {2840: "United States", 2826: "United Kingdom", 2356: "India", 2372: "Ireland", 2554: "New Zealand",
         2752: "Sweden"}
USA, UK, INDIA, IRELAND, NZ, SWEDEN = 2840, 2826, 2356, 2372, 2554, 2752
CFG = {"countries": [USA, UK], "candidate_countries": [IRELAND, NZ, SWEDEN], "tag": "core_tag",
       "regime_start": "2026-11-01"}
ALL_ON = {**{lever: True for lever in A.LEVER_OF.values()}, "country_tests": True}


def target(geo):
    return {"geo": geo, "resource_name": f"r{geo}"}


def made(kind, days_ago, **params):
    """A change in the agent's ledger, `days_ago` days before TODAY."""
    when = datetime(TODAY.year, TODAY.month, TODAY.day, 12, tzinfo=timezone.utc) - timedelta(days=days_ago)
    return {"id": 1, "type": kind, "params": {"campaign_id": CID, **params}, "when": when.isoformat(timespec="seconds"),
            "undone": None}


def allowed(action, live, ledger=()):
    """Is this proposal inside every limit of ads_actions, on a campaign with these live targets?"""
    state = {"campaigns": {CID: {"status": "ENABLED", "budget": 50.0, "budget_id": 1, "budget_shared": False}},
             "locations": {CID: list(live)}}
    return A.validate(action, state, list(ledger), TODAY, levers=ALL_ON, managed={CID: CFG}, budget_cap=50.0)


def test_locations_plan_copies_the_config_and_only_then():
    assert R.locations_plan(CID, None, [], NAMES) is None                       # no list in the config
    live = [{"geo": 2840, "resource_name": "a"}, {"geo": 2356, "resource_name": "b"}]
    assert R.locations_plan(CID, [2840, 2356], live, NAMES) is None             # already matches
    action = R.locations_plan(CID, [2840, 2826], live, NAMES)
    assert action["type"] == A.LOCATIONS
    assert action["params"]["add"] == [2826]
    assert action["params"]["remove"] == [{"geo": 2356, "resource_name": "b"}]
    assert action["params"]["names"] == {"2826": "United Kingdom", "2356": "India"}
    assert "India, United States" in action["evidence"]
    worldwide = R.locations_plan(CID, [2840, 2826], [], NAMES)
    assert worldwide["params"]["add"] == [2826, 2840] and "every country" in worldwide["evidence"]
    assert worldwide["params"]["rule"] == A.LOC_CONFIG and allowed(worldwide, []) == (True, "")
    # Once the agent has set this campaign's countries, the list is not re-applied (no nagging, no fight).
    assert R.locations_plan(CID, [2840, 2826], [], NAMES, [made(A.LOCATIONS, 30, add=[2840, 2826])]) is None
    assert R.locations_plan(CID, [2840, 2826], [], NAMES, [made(A.LOCATIONS, 30, campaign_id=OTHER)]) is not None


def reading(verdict=ads_cohorts.FAILING, ratio=0.17, cost_per_reader=14.0, name_spend=846.0):
    return {"verdict": verdict, "quality_ratio": ratio, "cost_per_reader": cost_per_reader, "spend": name_spend,
            "start": "2026-11-30", "end": "2026-12-14", "simple_check": {"ratio": ratio},
            "ad": {"subscribers": 1322, "open_rate": 0.045, "invalid_share": 0.04}}


def test_regime_start_is_the_config_date_or_the_day_after_the_agent_reset_the_countries():
    assert R.regime_start({}, [], CID) is None
    assert R.regime_start(CFG, [], CID) == date(2026, 11, 1)
    reset = made(A.LOCATIONS, 10, add=[USA, UK])                                # no rule = the config list
    assert R.regime_start(CFG, [reset], CID) == TODAY - timedelta(days=9)
    cut = made(A.LOCATIONS, 4, rule=A.LOC_RESTRICT, remove=[target(INDIA)])
    assert R.regime_start(CFG, [reset, cut], CID) == TODAY - timedelta(days=3)
    single = [made(A.LOCATIONS, 2, rule=A.LOC_DROP, remove=[target(UK)]), made(A.LOCATIONS, 1, rule=A.LOC_TEST, add=[IRELAND])]
    assert R.regime_start(CFG, [reset] + single, CID) == TODAY - timedelta(days=9)   # judged country by country
    assert R.regime_start(CFG, [{**cut, "undone": "2026-12-20T00:00:00+00:00"}], CID) == date(2026, 11, 1)
    assert R.regime_start(CFG, [made(A.LOCATIONS, 4, campaign_id=OTHER)], CID) == date(2026, 11, 1)


def test_a_failing_campaign_that_reaches_too_far_is_cut_back_to_its_list():
    worldwide = R.restrict_plan(CID, CFG, [], reading(), NAMES, [])
    assert worldwide["params"]["rule"] == A.LOC_RESTRICT
    assert worldwide["params"]["add"] == [UK, USA] and worldwide["params"]["remove"] == []
    assert "17% of the organic rate" in worldwide["reason"] and "every country" in worldwide["evidence"]
    assert "\u2014" not in worldwide["reason"] + worldwide["evidence"]
    assert allowed(worldwide, [], [made(A.LOCATIONS, 60, add=[USA, UK])]) == (True, "")
    live = [target(USA), target(INDIA)]                                        # one listed, one not
    wider = R.restrict_plan(CID, CFG, live, reading(), NAMES, [])
    assert wider["params"]["add"] == [] and wider["params"]["remove"] == [target(INDIA)]   # keeps what is listed
    assert allowed(wider, live) == (True, "")
    # A country the agent dropped for cause is not brought back by the cut.
    dropped = [made(A.LOCATIONS, 40, rule=A.LOC_DROP, remove=[target(UK)])]
    assert R.restrict_plan(CID, CFG, [], reading(), NAMES, dropped)["params"]["add"] == [USA]


@pytest.mark.parametrize("live,read", [
    ([target(USA), target(UK)], reading()),                                    # failing, but inside its list
    ([target(USA)], reading()),                                                # a part of the list
    ([], reading(ads_cohorts.OK, 0.9)),                                        # worldwide and fine: left alone
    ([], reading(ads_cohorts.UNCERTAIN, 0.5)),
    ([], reading(ads_cohorts.TOO_SMALL, None)),
    ([], None),
])
def test_nothing_is_cut_back_without_a_failing_reading_and_a_reach_beyond_the_list(live, read):
    assert R.restrict_plan(CID, CFG, live, read, NAMES, []) is None
    assert R.restrict_plan(CID, {"countries": None}, [], reading(), NAMES, []) is None   # no list to go back to


def test_a_failing_verdict_moves_countries_only_when_the_simple_count_agrees():
    """The main reading says 17% of the organic rate. The independent count (who opened anything)
    says 18% of the organic share: both agree. If it said 105%, or could not be computed, neither is
    acted on. A cohort failing on invalid addresses needs no second opinion."""
    agrees = {**reading(), "simple_check": {"ratio": 0.18}}
    assert R.confirmed_failing(agrees)
    for check in ({"ratio": 1.05}, {"ratio": 1.0}, {"ratio": None}, {}, None):
        doubtful = {**reading(), "simple_check": check}
        assert not R.confirmed_failing(doubtful)
        assert R.restrict_plan(CID, CFG, [], doubtful, NAMES, []) is None
        found = {"coverage": 1.0, "countries": {USA: reading(ads_cohorts.OK, 0.9), INDIA: doubtful}}
        assert R.country_plan(CID, {**CFG, "candidate_countries": []}, [target(USA), target(INDIA)],
                              reading(ads_cohorts.UNCERTAIN, 0.6), found, {}, [], TODAY, NAMES) == []
    fake = {**reading(), "simple_check": {"ratio": 1.2}}
    fake["ad"] = {**fake["ad"], "invalid_share": 0.12}
    assert R.confirmed_failing(fake)
    assert not R.confirmed_failing(reading(ads_cohorts.OK, 0.9)) and not R.confirmed_failing(None)


def by_country(coverage=1.0, **verdicts):
    """A country-by-country reading: by_country(usa=("ok", 0.9), ...)."""
    ids = {"usa": USA, "uk": UK, "india": INDIA, "ireland": IRELAND, "nz": NZ}
    return {"coverage": coverage, "tagged": 1000, "located": int(1000 * coverage),
            "countries": {ids[k]: reading(v[0], v[1]) for k, v in verdicts.items()}}


def test_a_country_whose_own_subscribers_fail_is_dropped_worst_first_never_the_last():
    live = [target(USA), target(UK), target(INDIA)]
    found = by_country(usa=(ads_cohorts.OK, 0.95), uk=(ads_cohorts.FAILING, 0.30), india=(ads_cohorts.FAILING, 0.12))
    plan = R.country_plan(CID, CFG, live, reading(ads_cohorts.UNCERTAIN, 0.5), found, {}, [], TODAY, NAMES)
    assert [(a["params"]["rule"], a["params"]["remove"]) for a in plan] == [
        (A.LOC_DROP, [target(INDIA)]), (A.LOC_DROP, [target(UK)])]             # India (12%) before the UK (30%)
    assert "India open at 12% of the organic rate" in plan[0]["reason"]
    assert allowed(plan[0], live) == (True, "")
    both = by_country(usa=(ads_cohorts.FAILING, 0.2), uk=(ads_cohorts.FAILING, 0.3))
    plan = R.country_plan(CID, CFG, [target(USA), target(UK)], reading(), both, {}, [], TODAY, NAMES)
    assert [a["params"]["remove"] for a in plan] == [[target(USA)]]            # one country always stays


def test_countries_are_not_judged_until_most_tags_name_the_place():
    live = [target(USA), target(INDIA)]
    found = by_country(coverage=0.79, usa=(ads_cohorts.OK, 0.95), india=(ads_cohorts.FAILING, 0.12))
    assert R.country_plan(CID, CFG, live, reading(ads_cohorts.OK, 0.9), found, {}, [], TODAY, NAMES) == []
    assert R.country_plan(CID, CFG, live, reading(ads_cohorts.OK, 0.9), None, {}, [], TODAY, NAMES) == []
    found["coverage"] = 0.80
    assert len(R.country_plan(CID, CFG, live, reading(ads_cohorts.OK, 0.9), found, {}, [], TODAY, NAMES)) == 1


def test_candidates_go_on_test_two_at_a_time_when_the_campaign_passes_and_nothing_is_waiting():
    live = [target(USA), target(UK)]
    fine = by_country(usa=(ads_cohorts.OK, 0.95), uk=(ads_cohorts.OK, 0.9))
    plan = R.country_plan(CID, CFG, live, reading(ads_cohorts.OK, 0.94, 11.67), fine, {}, [], TODAY, NAMES)
    assert [(a["params"]["rule"], a["params"]["add"]) for a in plan] == [(A.LOC_TEST, [IRELAND, NZ])]
    assert plan[0]["params"]["names"] == {str(IRELAND): "Ireland", str(NZ): "New Zealand"}
    assert allowed(plan[0], live) == (True, "")
    for read in (reading(ads_cohorts.UNCERTAIN, 0.6), reading(ads_cohorts.TOO_SMALL, None), reading(), None):
        assert R.country_plan(CID, CFG, live, read, fine, {}, [], TODAY, NAMES) == []
    assert R.country_plan(CID, CFG, live, reading(ads_cohorts.OK, 0.94), fine, {}, [], TODAY, NAMES, tests_on=False) == []
    assert R.country_plan(CID, {**CFG, "candidate_countries": []}, live, reading(ads_cohorts.OK, 0.94), fine, {}, [],
                          TODAY, NAMES) == []


def test_the_next_test_waits_for_the_last_one_and_skips_what_was_tried_or_dropped():
    passing = reading(ads_cohorts.OK, 0.94, 11.67)
    live = [target(USA), target(UK), target(IRELAND), target(NZ)]
    began = [made(A.LOCATIONS, 30, rule=A.LOC_TEST, add=[IRELAND, NZ])]
    young = by_country(usa=(ads_cohorts.OK, 0.95), ireland=(ads_cohorts.TOO_SMALL, None))
    assert R.country_plan(CID, CFG, live, passing, young, {}, began, TODAY, NAMES) == []       # both still waiting
    judged = by_country(usa=(ads_cohorts.OK, 0.95), ireland=(ads_cohorts.OK, 0.9), nz=(ads_cohorts.UNCERTAIN, 0.6))
    plan = R.country_plan(CID, CFG, live, passing, judged, {}, began, TODAY, NAMES)
    assert [a["params"]["add"] for a in plan] == [[SWEDEN]]                    # the only candidate never tried
    old = [made(A.LOCATIONS, 56, rule=A.LOC_TEST, add=[IRELAND, NZ])]          # eight weeks and still too small
    assert [a["params"]["add"] for a in R.country_plan(CID, CFG, live, passing, young, {}, old, TODAY, NAMES)] == [[SWEDEN]]
    failed = by_country(usa=(ads_cohorts.OK, 0.95), ireland=(ads_cohorts.FAILING, 0.2), nz=(ads_cohorts.OK, 0.9))
    plan = R.country_plan(CID, CFG, live, passing, failed, {}, began, TODAY, NAMES)
    assert [(a["params"]["rule"], a["params"]["remove"]) for a in plan] == [(A.LOC_DROP, [target(IRELAND)])]
    # Ireland was dropped and NZ kept: the next test offers Sweden, never Ireland again.
    history = began + [made(A.LOCATIONS, 2, rule=A.LOC_DROP, remove=[target(IRELAND)])]
    live = [target(USA), target(UK), target(NZ)]
    kept = by_country(usa=(ads_cohorts.OK, 0.95), nz=(ads_cohorts.OK, 0.9))
    assert [a["params"]["add"] for a in R.country_plan(CID, CFG, live, passing, kept, {}, history, TODAY, NAMES)] == [[SWEDEN]]


def test_a_country_on_test_that_takes_over_a_third_of_the_spend_is_dropped_before_it_is_judged():
    """Last 7 days: US $200, Ireland $130, NZ $20, total $350. Ireland holds 130/350 = 37%, over the
    35% limit; at $120 it would hold 120/340 = 35.3%, at $110 it holds 110/330 = 33.3% and stays."""
    live = [target(USA), target(IRELAND), target(NZ)]
    began = [made(A.LOCATIONS, 9, rule=A.LOC_TEST, add=[IRELAND, NZ])]
    spend = {USA: 200.0, IRELAND: 130.0, NZ: 20.0}
    plan = R.country_plan(CID, CFG, live, reading(ads_cohorts.OK, 0.9), None, spend, began, TODAY, NAMES)
    assert [(a["params"]["rule"], a["params"]["remove"]) for a in plan] == [(A.LOC_CROWDED, [target(IRELAND)])]
    assert "Ireland took 37% of the last 7 days' spend" in plan[0]["evidence"]
    assert allowed(plan[0], live, began) == (True, "")
    assert R.country_plan(CID, CFG, live, None, None, {**spend, IRELAND: 110.0}, began, TODAY, NAMES) == []
    # A proven country may take any share, and so may a tested one once its own reading exists.
    assert R.country_plan(CID, CFG, live, None, None, {USA: 340.0, IRELAND: 10.0}, began, TODAY, NAMES) == []
    judged = by_country(usa=(ads_cohorts.OK, 0.9), ireland=(ads_cohorts.OK, 0.9), nz=(ads_cohorts.OK, 0.9))
    plan = R.country_plan(CID, {**CFG, "candidate_countries": [IRELAND, NZ]}, live, reading(ads_cohorts.OK, 0.9),
                          judged, spend, began, TODAY, NAMES)
    assert plan == []


# ---------- the tracking tag ----------

BARE = "https://programs.example.org/test.html?utm_source=google&utm_medium=cpc&utm_campaign=core_tag"
FULL = BARE + "__{loc_physical_ms}__{device}__{assetgroupid}"


def test_tracking_plan_completes_a_bare_tag_once():
    groups = [{"id": 7, "final_urls": [BARE]}, {"id": 8, "final_urls": [FULL]},
              {"id": 9, "final_urls": ["https://programs.example.org/other.html"]}, {"id": 10, "final_urls": []}]
    plan = R.tracking_plan(CID, CFG, groups, [], TODAY)
    assert [(a["type"], a["params"]["asset_group_id"]) for a in plan] == [(A.TRACKING, 7)]
    assert plan[0]["params"]["old_url"] == BARE and plan[0]["params"]["new_url"] == FULL
    assert "\u2014" not in plan[0]["reason"] + plan[0]["evidence"]
    state = {"campaigns": {CID: {"status": "ENABLED", "budget": 50.0, "budget_id": 1, "budget_shared": False}},
             "asset_groups": {CID: groups}}
    assert A.validate(plan[0], state, [], TODAY, levers=ALL_ON, managed={CID: CFG}, budget_cap=50.0) == (True, "")
    # After the agent took a change back, it does not try again for 90 days.
    taken_back = [made(A.TRACKING, 5, asset_group_id=7, old_url=FULL, new_url=BARE, rule=A.TAG_REVERT)]
    assert R.tracking_plan(CID, CFG, groups, taken_back, TODAY) == []
    assert len(R.tracking_plan(CID, CFG, groups, [made(A.TRACKING, 90, asset_group_id=7, old_url="a", new_url="b")], TODAY)) == 1


def test_a_tag_change_is_taken_back_when_sign_ups_stop_reaching_the_list():
    """The tag changed 4 days ago. The 3 full days since: Google counted 12 + 9 + 4 = 25 sign-ups."""
    change = made(A.TRACKING, 4, asset_group_id=7, old_url=BARE, new_url=FULL)
    counted = {TODAY - timedelta(days=3): 12, TODAY - timedelta(days=2): 9, TODAY - timedelta(days=1): 4,
               TODAY - timedelta(days=4): 50}                                  # the day of the change is not counted
    back = R.tag_broken(change, counted, {}, TODAY)
    assert back["params"] == {"campaign_id": CID, "asset_group_id": 7, "old_url": FULL, "new_url": BARE,
                              "rule": A.TAG_REVERT}
    assert "25 sign-ups counted by Google, 0 new subscribers" in back["evidence"]
    assert R.tag_broken(change, counted, {TODAY - timedelta(days=2): 1}, TODAY) is None       # one arrived: it works
    assert R.tag_broken(change, {TODAY - timedelta(days=1): 19}, {}, TODAY) is None           # too few to tell
    assert R.tag_broken(made(A.TRACKING, 1, asset_group_id=7, old_url=BARE, new_url=FULL), counted, {}, TODAY) is None
    assert R.tag_broken(made(A.TRACKING, 11, asset_group_id=7, old_url=BARE, new_url=FULL), counted, {}, TODAY) is None
    reverted = made(A.TRACKING, 4, asset_group_id=7, old_url=FULL, new_url=BARE, rule=A.TAG_REVERT)
    assert R.tag_broken(reverted, counted, {}, TODAY) is None


def test_a_review_that_outlasts_a_day_after_the_agents_url_change_is_reported():
    pending = [{"id": 7, "primary_status_reasons": ["ASSET_GROUP_UNDER_REVIEW"]}]
    changed = lambda days: [made(A.TRACKING, days, asset_group_id=7, old_url=BARE, new_url=FULL)]  # noqa: E731
    assert R.review_note(pending, changed(0), TODAY) is None                   # the same day: normal
    assert "still reviewing the asset group 1 day after" in R.review_note(pending, changed(1), TODAY)
    assert "3 days after" in R.review_note(pending, changed(3), TODAY)
    assert R.review_note(pending, changed(11), TODAY) is None                  # not the agent's doing any more
    assert R.review_note(pending, [], TODAY) is None                           # the agent never touched it
    assert R.review_note([{"id": 7, "primary_status_reasons": []}], changed(1), TODAY) is None
    assert R.review_note([{"id": 8, "primary_status_reasons": ["ASSET_GROUP_UNDER_REVIEW"]}], changed(1), TODAY) is None
    assert "\u2014" not in R.review_note(pending, changed(1), TODAY)


def test_an_unfilled_tag_is_said_plainly_once_the_week_checked_lies_after_the_change():
    empty = {"clicks": 4000, "with_place": 1200}                               # 30% of clicks carry the place
    note = R.tag_fill_note("Core", empty, 8)
    assert "completed 8 days ago" in note and "only 1,200 of the last 7 days' 4,000 clicks" in note
    assert "\u2014" not in note
    assert R.tag_fill_note("Core", empty, 7) is None                           # the week still holds old clicks
    assert R.tag_fill_note("Core", {"clicks": 4000, "with_place": 2000}, 8) is None      # half is enough
    assert R.tag_fill_note("Core", {"clicks": 99, "with_place": 0}, 8) is None           # too few clicks to say
    assert R.tag_fill_note("Core", empty, None) is None                        # the agent never changed the tag
    assert R.tag_fill_note("Core", None, 30) is None


# ---------- the quality reading's window ----------

def test_eval_window():
    assert R.eval_window(TODAY, None) == (date(2026, 11, 17), date(2026, 12, 14))        # 28 days ending a week ago
    assert R.eval_window(TODAY, date(2026, 11, 30)) == (date(2026, 11, 30), date(2026, 12, 14))
    assert R.eval_window(TODAY, date(2026, 12, 8)) == (date(2026, 12, 8), date(2026, 12, 14))   # exactly 7 days
    assert R.eval_window(TODAY, date(2026, 12, 9)) is None                               # 6 days: too early
    assert R.eval_window(TODAY, date(2026, 1, 1)) == (date(2026, 11, 17), date(2026, 12, 14))


# ---------- budget moves ----------

def campaigns(a=30.0, b=20.0):
    return {CID: {"name": "Worldwide", "status": "ENABLED", "budget": a, "budget_id": 1, "budget_shared": False},
            OTHER: {"name": "Core", "status": "ENABLED", "budget": b, "budget_id": 2, "budget_shared": False}}


def test_a_lone_failing_campaign_is_cut_by_a_step_unless_its_countries_were_just_fixed():
    """$30 a day, failing, nowhere better to send the money: 20% down, to $24."""
    only = {CID: campaigns()[CID]}
    actions, notes = R.budget_plan({CID: reading()}, only, 50.0)
    assert notes == [] and [(a["params"]["old"], a["params"]["new"]) for a in actions] == [(30.0, 24.0)]
    assert "nowhere better" in actions[0]["reason"] and "\u2014" not in actions[0]["reason"]
    assert R.budget_plan({CID: reading()}, only, 50.0, handled={CID}) == ([], [])   # a country change answered it
    low = {CID: {**only[CID], "budget": 5.4}}                                  # 20% down would pass the $5 floor
    assert R.budget_plan({CID: reading()}, low, 50.0) == ([], [])              # $0.40 is not worth a change
    near = {CID: {**only[CID], "budget": 6.0}}
    assert [a["params"]["new"] for a in R.budget_plan({CID: reading()}, near, 50.0)[0]] == [5.0]


def test_a_passing_campaign_limited_by_budget_climbs_back_toward_the_cap():
    """$24 a day after a cut, passing again and limited by budget: 20% up is $28.80. With only $3 of
    room under the cap (another $23 is enabled elsewhere) it gets the $3."""
    ok = {CID: reading(ads_cohorts.OK, 0.94, 11.67)}
    one = {CID: {**campaigns(a=24.0)[CID], "constrained": True}}
    actions, _ = R.budget_plan(ok, one, 50.0)
    assert [(a["params"]["old"], a["params"]["new"]) for a in actions] == [(24.0, 28.8)]
    assert [a["params"]["new"] for a in R.budget_plan(ok, one, 50.0, account_total=47.0)[0]] == [27.0]
    assert R.budget_plan(ok, one, 50.0, account_total=49.8) == ([], [])        # under 50 cents of room
    assert R.budget_plan(ok, {CID: {**one[CID], "constrained": False}}, 50.0) == ([], [])   # it is not asking for more
    assert R.budget_plan({CID: reading(ads_cohorts.UNCERTAIN, 0.5, 12.0)}, one, 50.0) == ([], [])
    at_cap = {CID: {**campaigns(a=50.0)[CID], "constrained": True}}
    assert R.budget_plan(ok, at_cap, 50.0) == ([], [])


def test_budget_moves_from_the_failing_campaign_to_the_one_with_the_cheapest_readers():
    """Worldwide ($30) fails, Core ($20) passes. Worldwide may give 20% of 30 = $6, but Core may only
    gain 20% of 20 = $4 in one step, so $4 moves: 26 and 24, total still 50."""
    evals = {CID: reading(), OTHER: reading(ads_cohorts.OK, 0.94, 11.67)}
    actions, notes = R.budget_plan(evals, campaigns(), 50.0)
    assert notes == []
    by = {a["params"]["campaign_id"]: a["params"] for a in actions}
    assert (by[CID]["old"], by[CID]["new"]) == (30.0, 26.0)
    assert (by[OTHER]["old"], by[OTHER]["new"]) == (20.0, 24.0)
    assert sum(p["new"] for p in by.values()) == pytest.approx(50.0)
    assert "fail the quality floor" in actions[0]["reason"] and "17%" in actions[0]["reason"]
    # Every proposal is inside the limits ads_actions enforces.
    state = {"campaigns": campaigns()}
    managed = {CID: {"name": "Worldwide"}, OTHER: {"name": "Core"}}
    levers = {lever: True for lever in A.LEVER_OF.values()}
    for action in actions:
        assert A.validate(action, state, [], TODAY, levers=levers, managed=managed, budget_cap=50.0) == (True, "")
        state["campaigns"][action["params"]["campaign_id"]]["budget"] = action["params"]["new"]


def test_budget_moves_on_cost_per_reader_only_past_a_25_percent_gap():
    ok = ads_cohorts.OK
    wide = {CID: reading(ok, 0.9, 12.5), OTHER: reading(ok, 0.9, 10.0)}       # exactly 25% dearer
    actions, _ = R.budget_plan(wide, campaigns(), 50.0)
    assert {a["params"]["campaign_id"]: a["params"]["new"] for a in actions} == {CID: 26.0, OTHER: 24.0}
    close = {CID: reading(ok, 0.9, 12.4), OTHER: reading(ok, 0.9, 10.0)}
    assert R.budget_plan(close, campaigns(), 50.0) == ([], [])


def test_budget_plan_never_takes_a_campaign_under_the_floor_and_skips_paused_or_unread_ones():
    evals = {CID: reading(), OTHER: reading(ads_cohorts.OK, 0.94, 11.67)}
    actions, _ = R.budget_plan(evals, campaigns(a=5.2), 50.0)          # could give only $0.20: not worth a change
    assert actions == []
    paused = campaigns()
    paused[CID]["status"] = "PAUSED"
    assert R.budget_plan(evals, paused, 50.0) == ([], [])
    assert R.budget_plan({OTHER: evals[OTHER]}, campaigns(), 50.0) == ([], [])   # no reading for the other one
    too_small = {CID: reading(ads_cohorts.TOO_SMALL, None, None), OTHER: evals[OTHER]}
    assert R.budget_plan(too_small, campaigns(), 50.0) == ([], [])


def account(*budgets, unmanaged=()):
    """Enabled campaigns: the managed ones (ids 111, 222, ...) then unmanaged ones (ids 901, ...)."""
    out = [{"id": CID * (i + 1), "name": f"Managed {i + 1}", "status": "ENABLED", "budget": b, "budget_id": i + 1,
            "budget_shared": False} for i, b in enumerate(budgets)]
    return out + [{"id": 901 + i, "name": f"By hand {i + 1}", "status": "ENABLED", "budget": b, "budget_id": 90 + i,
                   "budget_shared": False} for i, b in enumerate(unmanaged)]


def test_the_cap_guard_cuts_managed_campaigns_in_proportion_to_what_they_can_give():
    """Managed $30 and $20, someone enabled a $15 campaign: $65 against $50, $15 over. Above their $5
    floors the managed ones can give $25 and $15, $40 together, so each gives 15/40 = 37.5% of that:
    $9.375 and $5.625, rounded up to $9.38 and $5.63. New budgets $20.62 and $14.37; the account is at
    20.62 + 14.37 + 15 = $49.99."""
    campaigns_now = account(30.0, 20.0, unmanaged=[15.0])
    actions, notes = R.cap_guard(campaigns_now, {CID, OTHER}, 50.0)
    assert notes == []
    assert [(a["params"]["campaign_id"], a["params"]["new"]) for a in actions] == [(CID, 20.62), (OTHER, 14.37)]
    assert all(a["params"]["rule"] == A.BUDGET_CAP_RULE for a in actions)
    assert "$65.00" in actions[0]["evidence"]
    state = {"campaigns": {c["id"]: dict(c) for c in campaigns_now}}
    for action in actions:                                                     # each cut passes the limits in turn
        assert A.validate(action, state, [], TODAY, levers=ALL_ON, managed={CID: {}, OTHER: {}}, budget_cap=50.0) == (True, "")
        state["campaigns"][action["params"]["campaign_id"]]["budget"] = action["params"]["new"]
    assert sum(c["budget"] for c in state["campaigns"].values()) == pytest.approx(49.99)


def test_the_cap_guard_leaves_an_account_inside_the_cap_alone_and_says_what_it_cannot_fix():
    assert R.cap_guard(account(30.0, 20.0), {CID, OTHER}, 50.0) == ([], [])
    paused = account(30.0, 20.0) + [{"id": 901, "name": "Old", "status": "PAUSED", "budget": 99.0, "budget_id": 9,
                                     "budget_shared": False}]
    assert R.cap_guard(paused, {CID, OTHER}, 50.0) == ([], [])
    # A $60 campaign someone enabled by hand: the managed one goes to its $5 floor and the note names the rest.
    actions, notes = R.cap_guard(account(50.0, unmanaged=[60.0]), {CID}, 50.0)
    assert [a["params"]["new"] for a in actions] == [5.0]
    assert len(notes) == 1 and "$65.00 a day" in notes[0] and "By hand 1 ($60.00)" in notes[0]
    assert "\u2014" not in notes[0]


# ---------- search terms ----------

def term(text, cost=5.0, conversions=1, impressions=100, clicks=10):
    return {"term": text, "cost": cost, "conversions": conversions, "impressions": impressions, "clicks": clicks}


def test_brand_phrase_takes_whole_words():
    assert R._brand_phrase("free clearerthinking.org quiz") == "clearerthinking org"
    assert R._brand_phrase("clearer thinking rationality test") == "clearer thinking"
    assert R._brand_phrase("how rational are you really") == "how rational are you"
    assert R._brand_phrase("rationality test") is None


def test_brand_negatives_block_each_brand_wording_once():
    terms = [term("clearer thinking test", 2.0), term("clearer thinking quiz free", 1.5), term("iq test", 30.0),
             term("spencer greenberg podcast", 0.5), term("clearer thinking never shown", impressions=0)]
    existing = [{"text": "spencer greenberg", "match_type": "PHRASE"}]
    actions = R.brand_negatives(CID, terms, existing)
    assert [a["params"]["text"] for a in actions] == ["clearer thinking"]
    assert actions[0]["params"]["match_type"] == "PHRASE"
    assert "3 search term(s)" in actions[0]["evidence"] and "$8.50" in actions[0]["evidence"]
    assert R.brand_negatives(CID, terms, existing + [{"text": "clearer thinking", "match_type": "PHRASE"}]) == []


def test_search_terms_to_judge_are_the_costly_unblocked_non_brand_ones():
    terms = [term("iq test", 30.0), term("cheap", 2.99), term("clearer thinking test", 9.0),
             term("mensa practice exam", 8.0), term("personality quiz", 3.0)]
    picked = R.search_terms_to_judge(terms, [{"text": "mensa", "match_type": "PHRASE"}])
    assert [t["term"] for t in picked] == ["iq test", "personality quiz"]
    many = [term(f"search {i}", 3.0 + i) for i in range(80)]
    assert len(R.search_terms_to_judge(many, [])) == R.SEARCH_TERM_MAX
    assert R.search_terms_to_judge(many, [])[0]["term"] == "search 79"


# ---------- placements ----------

def placement(pid, impressions, kind="YOUTUBE_VIDEO", name="A video"):
    return {"placement": pid, "type": kind, "name": name, "impressions": impressions}


def test_placements_to_judge_need_size_and_share():
    shown = [placement("big", 6000), placement("mid", 2000), placement("small", 1999),
             placement("google", 500000, "GOOGLE_PRODUCTS"), placement("done", 9000)]
    picked = R.placements_to_judge(shown, [{"type": "YOUTUBE_VIDEO", "value": "done"}], 400000)
    assert [p["placement"] for p in picked] == ["big", "mid"]
    assert picked[0]["share"] == pytest.approx(0.015)
    assert [p["placement"] for p in R.placements_to_judge(shown, [], 1_000_000)] == ["big", "done"]   # 2,000 is now 0.2%
    assert R.placements_to_judge(shown, [], 0) == []


def test_placement_concentration_by_hand():
    shown = [placement("a", 3000), placement("b", 1000), placement("c", 1000), placement("g", 95000, "GOOGLE_PRODUCTS")]
    c = R.placement_concentration(shown, 100000, top=2)
    assert c == {"top": 2, "impressions": 4000, "share": pytest.approx(0.04)}
    assert R.placement_concentration([], 0)["share"] == 0.0


def test_placement_action_shapes_each_kind():
    video = R.placement_action({**placement("dQw4w9WgXcQ", 6000, name="Class 10 maths"), "share": 0.015}, "For pupils.")
    assert video["params"] == {"kind": "youtube_video", "value": "dQw4w9WgXcQ", "label": "Class 10 maths"}
    assert "6,000 impressions" in video["evidence"] and "1.5%" in video["evidence"]
    site = R.placement_action(placement("https://Example.com/Games/", 6000, "WEBSITE"), "Games.")
    assert site["params"]["value"] == "example.com/games"
    assert R.placement_action(placement("x", 6000, "GOOGLE_PRODUCTS"), "no") is None


# ---------- assets ----------

def asset(asset_id, impressions, conversions, field_type="HEADLINE", status="ENABLED", text=None, approval="APPROVED"):
    return {"asset_group_id": 7, "asset_id": asset_id, "field_type": field_type, "status": status,
            "text": text or f"Line {asset_id}", "name": "", "impressions": impressions, "conversions": conversions,
            "approval": approval}


def test_weakest_asset_by_hand():
    """Four headlines at 2.0 sign-ups per 1,000 impressions and one at 0.5: the median is 2.0, the
    bar is 40% of it (0.8), so the 0.5 one is paused. At 1.0 it would stay."""
    peers = [asset(i, 10000, 20) for i in range(1, 5)]
    actions = R.weakest_assets(CID, peers + [asset(5, 10000, 5)])
    assert len(actions) == 1
    assert actions[0]["params"] == {"campaign_id": CID, "asset_group_id": 7, "asset_id": 5,
                                    "field_type": "HEADLINE", "label": "Line 5"}
    assert "0.50 per 1,000" in actions[0]["evidence"] and "2.00 per 1,000" in actions[0]["evidence"]
    assert R.weakest_assets(CID, peers + [asset(5, 10000, 10)]) == []


def test_weakest_asset_needs_enough_peers_and_impressions():
    peers = [asset(i, 10000, 20) for i in range(1, 4)]
    assert R.weakest_assets(CID, peers[:2] + [asset(5, 10000, 0)]) == []                # three in all: too few to compare
    assert len(R.weakest_assets(CID, peers + [asset(5, 10000, 0)])) == 1                # four, the weakest among them
    assert R.weakest_assets(CID, peers + [asset(4, 10000, 20), asset(5, 4999, 0)]) == []    # barely shown
    assert R.weakest_assets(CID, peers + [asset(4, 10000, 20), asset(5, 10000, 0, status="PAUSED")]) == []
    logos = [asset(i, 10000, 20, "LOGO") for i in range(1, 5)] + [asset(5, 10000, 0, "LOGO")]
    assert R.weakest_assets(CID, logos) == []                                           # a kind it never pauses
    assert R.weakest_assets(CID, [asset(i, 10000, 0) for i in range(1, 6)]) == []       # nobody converts: no signal


def test_text_slots_and_disapproved():
    assets = [asset(i, 0, 0) for i in range(1, 14)] + [asset(20 + i, 0, 0, "DESCRIPTION") for i in range(5)]
    assets.append(asset(99, 0, 0, status="PAUSED"))
    assert R.text_slots(assets) == {(7, "HEADLINE"): 2, (7, "LONG_HEADLINE"): 5}
    flagged = [asset(1, 0, 0, approval="DISAPPROVED"), asset(2, 0, 0, approval="APPROVED_LIMITED"),
               asset(3, 0, 0), asset(4, 0, 0, status="PAUSED", approval="DISAPPROVED")]
    assert [a["asset_id"] for a in R.disapproved(flagged)] == [1, 2]


def test_zero_sign_ups_where_under_ten_were_expected_is_not_evidence():
    """The case the first dry run met (2026-12-22): an image with 0 sign-ups on 5,526 impressions
    whose peers' median is 0.12 per 1,000. At that rate it would have had 0.7 sign-ups, so zero
    says nothing and the image stays."""
    images = [asset(1, 60000, 9, "MARKETING_IMAGE"), asset(2, 50000, 6, "MARKETING_IMAGE"),
              asset(3, 40000, 4, "MARKETING_IMAGE"), asset(4, 5526, 0, "MARKETING_IMAGE")]
    assert R.weakest_assets(CID, images) == []


def test_the_weakest_asset_is_picked_among_those_shown_often_enough_to_judge():
    """Median 1.0 per 1,000. Asset 5 has the lowest rate (0 sign-ups) but on 6,000 impressions only 6
    were expected, under the 10 needed, so it is not judged. Asset 4 is: 30 expected, 9 seen (0.3 per
    1,000, under 40% of the median), so that is the one paused."""
    peers = [asset(i, 10000, 10) for i in range(1, 4)] + [asset(4, 30000, 9), asset(5, 6000, 0), asset(6, 10000, 15)]
    picked = R.weakest_assets(CID, peers)
    assert [a["params"]["asset_id"] for a in picked] == [4]
    assert "would have given about 30" in picked[0]["evidence"]
    peers[4]["impressions"] = 10000         # now 10 were expected of asset 5 and none came: it is the weakest
    assert R.weakest_assets(CID, peers)[0]["params"]["asset_id"] == 5


def test_weakest_asset_evidence_names_the_window_it_was_read_over():
    peers = [{"asset_group_id": 7, "asset_id": i, "field_type": "HEADLINE", "status": "ENABLED", "text": f"H{i}",
              "name": "", "impressions": 10000, "conversions": c} for i, c in enumerate([20, 20, 20, 20, 2])]
    assert "impressions since 2026-12-25 (" in R.weakest_assets(CID, peers, "since 2026-12-25")[0]["evidence"]
    assert "impressions in 30 days (" in R.weakest_assets(CID, peers)[0]["evidence"]
