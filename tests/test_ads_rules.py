"""ads_rules: the Google Ads agent's arithmetic decisions. Pure functions, hand-worked cases."""
from datetime import date, timedelta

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


# ---------- countries ----------

NAMES = {2840: "United States", 2826: "United Kingdom", 2356: "India"}


def test_locations_plan_copies_the_config_and_only_then():
    assert R.locations_plan(CID, None, [], NAMES) is None                       # Igor has not decided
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


def reading(verdict=ads_cohorts.FAILING, ratio=0.17, cost_per_reader=14.0, name_spend=846.0):
    return {"verdict": verdict, "quality_ratio": ratio, "cost_per_reader": cost_per_reader, "spend": name_spend,
            "start": "2026-11-30", "end": "2026-12-14",
            "ad": {"subscribers": 1322, "open_rate": 0.045}}


def test_geography_decision_is_asked_only_of_a_failing_worldwide_campaign():
    cfg = {"countries": None, "proven_countries": [2840, 2826]}
    text = R.geography_decision("Core", cfg, [], reading(), 351.4, NAMES)
    assert "17% of the organic rate" in text and "$351" in text
    assert "United States, United Kingdom" in text and "restore the countries" in text
    assert "\u2014" not in text
    assert R.geography_decision("Core", cfg, [], reading(ads_cohorts.OK, 0.9), 351.4, NAMES) is None
    assert R.geography_decision("Core", cfg, [], reading(ads_cohorts.UNCERTAIN, 0.5), 351.4, NAMES) is None
    assert R.geography_decision("Core", cfg, [], None, 351.4, NAMES) is None
    assert R.geography_decision("Core", cfg, [2840], reading(), 351.4, NAMES) is None          # it has targets
    assert R.geography_decision("Core", {"countries": [2840]}, [], reading(), 351.4, NAMES) is None   # decided already
    bare = R.geography_decision("Core", {"countries": None}, [], reading(), 351.4, NAMES)
    assert "runs worldwide" in bare and "recommendation" not in bare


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


def test_a_failing_campaign_with_nowhere_better_keeps_its_budget_and_is_escalated():
    only = {CID: campaigns()[CID]}
    actions, notes = R.budget_plan({CID: reading()}, only, 50.0)
    assert actions == []
    assert len(notes) == 1 and "Worldwide" in notes[0] and "kept the budget" in notes[0]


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


def test_budget_plan_says_so_when_the_account_is_over_the_cap():
    evals = {CID: reading(ads_cohorts.OK, 0.9, 10.0), OTHER: reading(ads_cohorts.OK, 0.9, 10.0)}
    actions, notes = R.budget_plan(evals, campaigns(40.0, 30.0), 50.0)
    assert actions == [] and len(notes) == 1 and "$70.00" in notes[0]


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


def test_budget_plan_does_not_repeat_a_question_already_asked():
    only = {CID: campaigns()[CID]}
    assert R.budget_plan({CID: reading()}, only, 50.0, already_asked={CID}) == ([], [])
