"""ads_actions: every limit on what the Google Ads agent may change. No network: the account calls
are replaced, and `validate` is pure."""
import copy
from datetime import date, datetime, timedelta, timezone

import pytest

import ads_actions as A

TODAY = date(2026, 12, 21)
CID, OTHER, UNMANAGED = 111, 222, 999
GROUP = 7
URL = "https://programs.example.org/test.html?utm_source=google&utm_medium=cpc&utm_campaign=core_tag"
TAGGED = URL + "__{loc_physical_ms}__{device}__{assetgroupid}"
MANAGED = {CID: {"name": "Core", "countries": None, "tag": "core_tag"},
           OTHER: {"name": "Tier two", "countries": [2840, 2826], "candidate_countries": [2372, 2554, 2752],
                   "tag": "tier_two"}}
LEVERS = {**{lever: True for lever in A.LEVER_OF.values()}, "country_tests": True}


def asset(asset_id, field_type, text="", status="ENABLED", group=GROUP):
    return {"asset_group_id": group, "asset_id": asset_id, "field_type": field_type, "status": status,
            "text": text, "name": "", "impressions": 0, "conversions": 0.0}


@pytest.fixture
def state():
    return {
        "campaigns": {
            CID: {"status": "ENABLED", "budget": 30.0, "budget_id": 1, "budget_shared": False},
            OTHER: {"status": "ENABLED", "budget": 20.0, "budget_id": 2, "budget_shared": False},
            UNMANAGED: {"status": "PAUSED", "budget": 99.0, "budget_id": 3, "budget_shared": False},
        },
        "negatives": {CID: [{"text": "clearer thinking", "match_type": "PHRASE"},
                            {"text": "mensa", "match_type": "EXACT"}]},
        "search_terms": {CID: [{"term": "iq test", "conversions": 60, "cost": 30.0},
                               {"term": "free iq test online", "conversions": 20, "cost": 9.0},
                               {"term": "clearer thinking test", "conversions": 19, "cost": 4.0},
                               {"term": "police exam practice", "conversions": 1, "cost": 6.0}]},
        "exclusions": [{"type": "YOUTUBE_VIDEO", "value": "AAAAAAAAAAA"}],
        "assets": {CID: [asset(i, "HEADLINE", f"Headline {i}") for i in range(1, 7)]
                        + [asset(20 + i, "DESCRIPTION", f"Description {i}") for i in range(1, 4)]
                        + [asset(40, "LOGO")]},
        "locations": {CID: [], OTHER: [{"geo": 2840, "resource_name": "customers/1/campaignCriteria/222~2840"},
                                       {"geo": 2356, "resource_name": "customers/1/campaignCriteria/222~2356"}]},
        "asset_groups": {CID: [{"id": GROUP, "final_urls": [URL]}]},
    }


def act(action_type, reason="because", **params):
    return {"type": action_type, "params": params, "reason": reason}


def check(action, state, ledger=(), today=TODAY, **kw):
    kw.setdefault("levers", LEVERS)
    kw.setdefault("managed", MANAGED)
    kw.setdefault("budget_cap", 50.0)
    return A.validate(action, state, list(ledger), today, **kw)


def entry(kind, days_ago=0, undone=None, **params):
    when = datetime(TODAY.year, TODAY.month, TODAY.day, 12, tzinfo=timezone.utc) - timedelta(days=days_ago)
    return {"id": 1, "type": kind, "params": params, "when": when.isoformat(timespec="seconds"), "undone": undone}


def neg(text, match_type="PHRASE", campaign_id=CID):
    return act(A.NEGATIVE, campaign_id=campaign_id, text=text, match_type=match_type)


# ---------- helpers ----------

@pytest.mark.parametrize("negative, match_type, term, expected", [
    ("iq test", "PHRASE", "free iq test online", True),
    ("iq test", "PHRASE", "test my iq", False),          # same words, other order
    ("iq test", "PHRASE", "iq and test", False),         # not side by side
    ("iq test", "EXACT", "iq test", True),
    ("iq test", "EXACT", "free iq test", False),
    ("IQ  Test", "PHRASE", "iq test", True),             # case and spacing do not matter
    ("", "PHRASE", "iq test", False),
])
def test_blocks(negative, match_type, term, expected):
    assert A.blocks(negative, match_type, term) is expected


def test_is_brand():
    assert A.is_brand("clearer thinking rationality test")
    assert A.is_brand("ClearerThinking quiz")
    assert A.is_brand("spencer greenberg podcast")
    assert not A.is_brand("thinking clearly test")


def test_blocked_conversion_share_by_hand(state):
    """100 sign-ups in all. "iq test" as a phrase stops 60 + 20 non-brand ones (0.80), as an exact
    match only the 60 (0.60). The 19 brand sign-ups never count as a loss."""
    terms = state["search_terms"][CID]
    assert A.blocked_conversion_share("iq test", "PHRASE", terms) == pytest.approx(0.80)
    assert A.blocked_conversion_share("iq test", "EXACT", terms) == pytest.approx(0.60)
    assert A.blocked_conversion_share("clearer thinking", "PHRASE", terms) == 0.0
    assert A.blocked_conversion_share("iq test", "PHRASE", []) == 0.0


def test_recent_counts_only_live_entries_inside_the_window():
    ledger = [entry(A.NEGATIVE, 0, campaign_id=CID), entry(A.NEGATIVE, 6, campaign_id=CID),
              entry(A.NEGATIVE, 7, campaign_id=CID),                       # a day too old
              entry(A.NEGATIVE, 1, undone="2026-12-21T00:00:00+00:00", campaign_id=CID),
              entry(A.NEGATIVE, 1, campaign_id=OTHER), entry(A.PLACEMENT, 1)]
    assert len(A.recent(ledger, A.NEGATIVE, TODAY, 7, CID)) == 2
    assert len(A.recent(ledger, A.NEGATIVE, TODAY, 7)) == 3


def test_new_entry_numbers_changes_in_order():
    ledger = []
    first = A.new_entry(ledger, neg("police exam"), {"resource_name": "x"}, "weekly")
    ledger.append(first)
    second = A.new_entry(ledger, neg("driving test"), {"resource_name": "y"}, "weekly")
    assert (first["id"], second["id"]) == (1, 2)
    assert first["result"] == {"resource_name": "x"} and first["undone"] is None


# ---------- what every change needs ----------

def test_unknown_kind_missing_reason_switched_off_lever_and_unlisted_campaign(state):
    assert not check(act("delete_campaign", campaign_id=CID), state)[0]
    assert check(neg("police exam") | {"reason": "  "}, state) == (False, "no reason given")
    off = dict(LEVERS, negative_keywords=False)
    ok, why = check(neg("police exam"), state, levers=off)
    assert not ok and "switched off" in why
    ok, why = check(neg("police exam", campaign_id=UNMANAGED), state)
    assert not ok and "not in ads_config" in why
    ok, why = check(neg("police exam", campaign_id=OTHER) | {"params": {"campaign_id": 12345}}, state)
    assert not ok


# ---------- negative keywords ----------

def test_a_harmless_negative_passes(state):
    assert check(neg("police exam"), state) == (True, "")     # blocks 1 of 100 sign-ups


@pytest.mark.parametrize("text, match_type, fragment", [
    ("police exam", "BROAD", "never broad"),
    ("", "PHRASE", "empty or too long"),
    ("a b c d e f g h i j k", "PHRASE", "empty or too long"),
    ("iq", "PHRASE", "three letters"),
    ("test; drop", "PHRASE", "characters"),
    ("mensa", "EXACT", "already on the campaign"),
    ("clearer thinking quiz", "EXACT", "already covers it"),
    ("iq test", "PHRASE", "80.0% of the campaign's sign-ups"),
])
def test_negatives_that_are_refused(state, text, match_type, fragment):
    ok, why = check(neg(text, match_type), state)
    assert not ok and fragment in why


def test_negative_limits_per_week_and_in_total(state):
    week = [entry(A.NEGATIVE, 1, campaign_id=CID) for _ in range(A.LIMITS["negatives_per_week"])]
    ok, why = check(neg("police exam"), state, week)
    assert not ok and "this week" in why
    assert check(neg("police exam"), state, week[:-1])[0]
    state["negatives"][CID] = [{"text": f"word{i}", "match_type": "EXACT"} for i in range(A.LIMITS["negatives_total"])]
    ok, why = check(neg("police exam"), state)
    assert not ok and "already has 100" in why


# ---------- placements ----------

def place(kind, value):
    return act(A.PLACEMENT, kind=kind, value=value)


def test_placements_that_pass(state):
    assert check(place("youtube_video", "dQw4w9WgXcQ"), state)[0]
    assert check(place("youtube_channel", "UC" + "a" * 22), state)[0]
    assert check(place("website", "https://Example.com/games/"), state)[0]
    assert check(place("mobile_app", "2-com.example.game"), state)[0]


@pytest.mark.parametrize("kind, value, fragment", [
    ("youtube_video", "tooshort", "not a valid"),
    ("youtube_video", "AAAAAAAAAAA", "already excluded"),
    ("website", "youtube.com", "never excluded"),
    ("website", "https://m.youtube.com/watch", "never excluded"),
    ("website", "programs.clearerthinking.org", "never excluded"),
    ("website", "not a site", "not a valid"),
    ("billboard", "x", "unknown placement kind"),
])
def test_placements_that_are_refused(state, kind, value, fragment):
    ok, why = check(place(kind, value), state)
    assert not ok and fragment in why


def test_placement_weekly_limit_counts_the_whole_account(state):
    week = [entry(A.PLACEMENT, 2) for _ in range(A.LIMITS["placements_per_week"])]
    assert not check(place("youtube_video", "dQw4w9WgXcQ"), state, week)[0]
    assert check(place("youtube_video", "dQw4w9WgXcQ"), state, week[1:])[0]


# ---------- budgets ----------

def budget(new, old=30.0, campaign_id=CID, budget_id=1, **more):
    return act(A.BUDGET, campaign_id=campaign_id, budget_id=budget_id, old=old, new=new, **more)


def test_budget_steps(state):
    assert check(budget(24.0), state)[0]                               # exactly 20% down
    assert check(budget(28.5), state)[0]
    ok, why = check(budget(23.99), state)
    assert not ok and "at most 20%" in why
    ok, why = check(budget(36.0), state)                               # 20% up, but 36 + 20 > the $50 cap
    assert not ok and "above the $50.00 cap" in why
    assert check(budget(36.0), state, budget_cap=56.0)[0]
    assert not check(budget(30.0), state)[0]                           # no change
    assert not check(budget(-5), state)[0]
    assert not check(budget("24"), state)[0]


def test_budget_floor_stale_plan_shared_and_paused(state):
    state["campaigns"][CID]["budget"] = 6.0
    ok, why = check(budget(4.9, old=6.0), state)
    assert not ok and "under $5" in why
    ok, why = check(budget(5.5, old=30.0), state)
    assert not ok and "planned on" in why
    state["campaigns"][CID].update(budget=30.0, budget_shared=True)
    assert "shared budget" in check(budget(28.0), state)[1]
    state["campaigns"][CID].update(budget_shared=False, status="PAUSED")
    assert "not enabled" in check(budget(28.0), state)[1]


def test_budget_waits_two_weeks_but_the_other_half_of_todays_plan_is_allowed(state):
    ok, why = check(budget(28.0), state, [entry(A.BUDGET, 13, campaign_id=CID)])
    assert not ok and "less than 14 days ago" in why
    assert check(budget(28.0), state, [entry(A.BUDGET, 14, campaign_id=CID)])[0]
    assert check(budget(28.0), state, [entry(A.BUDGET, 0, campaign_id=CID)])[0]     # same day, same plan
    assert check(budget(28.0), state, [entry(A.BUDGET, 3, campaign_id=OTHER)])[0]   # another campaign


def test_the_cap_counts_every_enabled_campaign_of_the_account_and_no_paused_one(state):
    state["campaigns"][OTHER]["status"] = "PAUSED"
    assert check(budget(36.0), state)[0]      # 36 alone is under the cap; the paused ones are not counted
    state["campaigns"][UNMANAGED].update(status="ENABLED", budget=15.0)   # someone switched on a campaign
    ok, why = check(budget(36.0), state)      # 36 + 15 = 51: the cap is the account's, not the agent's list
    assert not ok and "$51.00 a day" in why
    assert check(budget(35.0), state)[0]      # 35 + 15 = 50, exactly the cap
    assert check(budget(24.0), state)[0]      # lowering is never stopped by the cap


def test_a_cut_made_for_the_cap_skips_the_step_and_the_waiting_time_and_nothing_else(state):
    state["campaigns"][UNMANAGED].update(status="ENABLED", budget=15.0)       # 30 + 20 + 15 = 65, cap 50
    cut = budget(15.0, rule=A.BUDGET_CAP_RULE)                                # 50% down in one go
    last_week = [entry(A.BUDGET, 3, campaign_id=CID)]
    assert check(cut, state, last_week) == (True, "")
    assert not check(budget(15.0), state)[0]                                  # the same cut without the rule
    ok, why = check(budget(31.0, rule=A.BUDGET_CAP_RULE), state)
    assert not ok and "only lowers" in why
    ok, why = check(budget(4.0, rule=A.BUDGET_CAP_RULE), state)
    assert not ok and "under $5" in why                                       # the floor still holds
    state["campaigns"][UNMANAGED]["status"] = "PAUSED"                        # 30 + 20 = 50: nothing to fix
    ok, why = check(cut, state)
    assert not ok and "inside the cap already" in why


# ---------- pausing a campaign ----------

def test_campaign_pause_only_by_the_no_signups_rule_and_once_a_day(state):
    stop = act(A.PAUSE_CAMPAIGN, campaign_id=CID, rule="no_signups")
    assert check(stop, state)[0]
    assert not check(act(A.PAUSE_CAMPAIGN, campaign_id=CID, rule="looks expensive"), state)[0]
    assert not check(stop, state, [entry(A.PAUSE_CAMPAIGN, 0, campaign_id=OTHER)])[0]
    assert check(stop, state, [entry(A.PAUSE_CAMPAIGN, 1, campaign_id=OTHER)])[0]
    state["campaigns"][CID]["status"] = "PAUSED"
    assert not check(stop, state)[0]


# ---------- assets ----------

def pause(asset_id, field_type="HEADLINE"):
    return act(A.PAUSE_ASSET, campaign_id=CID, asset_group_id=GROUP, asset_id=asset_id, field_type=field_type)


def test_asset_pause_keeps_the_minimum(state):
    assert check(pause(1), state)[0]                    # 6 headlines, 5 would be left
    state["assets"][CID][1]["status"] = "PAUSED"
    ok, why = check(pause(1), state)                    # 5 enabled, 4 would be left
    assert not ok and "only 4 HEADLINE" in why
    assert "not enabled" in check(pause(2), state)[1]
    assert "not linked" in check(pause(77), state)[1]
    assert "never paused" in check(pause(40, "LOGO"), state)[1]
    assert "only 2 DESCRIPTION" in check(pause(21, "DESCRIPTION"), state)[1]


def test_asset_pause_monthly_limit(state):
    month = [entry(A.PAUSE_ASSET, 29, campaign_id=CID) for _ in range(A.LIMITS["asset_pauses_per_30_days"])]
    assert not check(pause(1), state, month)[0]
    assert check(pause(1), state, month[1:])[0]


def text(words, field_type="HEADLINE"):
    return act(A.TEXT_ASSET, campaign_id=CID, asset_group_id=GROUP, field_type=field_type, text=words)


def test_text_assets_that_pass(state):
    assert check(text("Test how you reason"), state)[0]
    assert check(text("A free test of how you weigh evidence and make decisions.", "DESCRIPTION"), state)[0]


@pytest.mark.parametrize("words, field_type, fragment", [
    ("x" * 31, "HEADLINE", "31 characters"),
    ("", "HEADLINE", "0 characters"),
    ("Take the test now!", "HEADLINE", "exclamation"),
    ("The BIGGEST test", "HEADLINE", "capitals"),
    ("A test \u2014 for thinkers", "HEADLINE", "copy check"),
    ("headline 3", "HEADLINE", "already in the asset group"),
    ("Watch this", "YOUTUBE_VIDEO", "only headlines"),
])
def test_text_assets_that_are_refused(state, words, field_type, fragment):
    ok, why = check(text(words, field_type), state)
    assert not ok and fragment in why


def test_text_asset_limits(state):
    month = [entry(A.TEXT_ASSET, 10, campaign_id=CID) for _ in range(A.LIMITS["text_assets_per_30_days"])]
    assert "last 30 days" in check(text("Test how you reason"), state, month)[1]
    state["assets"][CID] += [asset(100 + i, "HEADLINE", f"More {i}") for i in range(9)]   # 15 headlines
    assert "already has 15" in check(text("Test how you reason"), state)[1]
    other_group = act(A.TEXT_ASSET, campaign_id=CID, asset_group_id=555, field_type="HEADLINE", text="Test how you reason")
    assert "asset group" in check(other_group, state)[1]


# ---------- countries ----------

def test_location_change_by_hand(state):
    add, remove = A.location_change(state["locations"][OTHER], [2840, 2826])
    assert add == [2826]
    assert [x["geo"] for x in remove] == [2356]
    assert A.location_change([], [2826, 2840]) == ([2826, 2840], [])
    assert A.location_change([{"geo": 2840, "resource_name": "r"}], [2840]) == ([], [])


def locations(campaign_id, add, remove=(), rule=None):
    more = {"rule": rule} if rule else {}
    return act(A.LOCATIONS, campaign_id=campaign_id, add=list(add), remove=list(remove), **more)


def test_the_config_list_is_applied_once_and_exactly(state):
    extra = state["locations"][OTHER][1]                                # India, targeted by hand
    right = locations(OTHER, [2826], [extra])
    assert check(right, state) == (True, "")
    ok, why = check(locations(CID, [2840]), state)                      # that campaign has no list at all
    assert not ok and "two lists" in why
    ok, why = check(locations(OTHER, [2826, 2124], [extra]), state)     # Canada is in neither list
    assert not ok and "two lists" in why
    ok, why = check(locations(OTHER, [2826]), state)                    # would leave India targeted
    assert not ok and "must leave the countries listed" in why
    ok, why = check(right, state, [entry(A.LOCATIONS, 40, campaign_id=OTHER)])
    assert not ok and "already set" in why
    assert check(right, state, [entry(A.LOCATIONS, 40, undone="2026-12-01T00:00:00+00:00", campaign_id=OTHER)])[0]
    ok, why = check(locations(OTHER, []), state)
    assert not ok and "would not change" in why


def test_a_country_change_must_match_the_live_campaign(state):
    extra = state["locations"][OTHER][1]
    ok, why = check(locations(OTHER, [2840], [extra]), state)           # the US is targeted already
    assert not ok and "no longer matches" in why
    ok, why = check(locations(OTHER, [2826], [{"geo": 2356, "resource_name": "someone else's"}]), state)
    assert not ok and "no longer matches" in why
    ok, why = check(locations(OTHER, [2826], [{"geo": 2076, "resource_name": "r"}]), state)   # Brazil is not live
    assert not ok and "no longer matches" in why
    ok, why = check(locations(OTHER, [], [], rule="because i say so"), state)
    assert not ok and "unknown reason" in why


def test_cutting_back_to_the_list_is_allowed_again_after_28_days_and_may_leave_a_part_of_it(state):
    usa, india = state["locations"][OTHER]
    first = [entry(A.LOCATIONS, 60, campaign_id=OTHER)]                 # the list was applied two months ago
    back = locations(OTHER, [2826], [india], rule=A.LOC_RESTRICT)
    assert check(back, state, first) == (True, "")
    assert check(locations(OTHER, [], [india], rule=A.LOC_RESTRICT), state, first)[0]   # the US alone: part of the list
    ok, why = check(back, state, first + [entry(A.LOCATIONS, 27, campaign_id=OTHER, rule=A.LOC_RESTRICT)])
    assert not ok and "last 28 days" in why
    assert check(back, state, first + [entry(A.LOCATIONS, 28, campaign_id=OTHER, rule=A.LOC_RESTRICT)])[0]
    ok, why = check(locations(OTHER, [2372], [india], rule=A.LOC_RESTRICT), state, first)   # a candidate is not the list
    assert not ok and "must leave the countries listed" in why


def test_one_country_is_dropped_at_a_time_and_never_the_last(state):
    usa, india = state["locations"][OTHER]
    assert check(locations(OTHER, [], [india], rule=A.LOC_DROP), state) == (True, "")
    ok, why = check(locations(OTHER, [], [usa, india], rule=A.LOC_DROP), state)
    assert not ok and ("one country" in why or "no country" in why)
    state["locations"][OTHER] = [usa]
    ok, why = check(locations(OTHER, [], [usa], rule=A.LOC_DROP), state)
    assert not ok and "every country" in why


def test_single_country_changes_are_paced_but_a_crowding_country_is_always_dropped(state):
    usa, india = state["locations"][OTHER]
    two = [entry(A.LOCATIONS, 5, campaign_id=OTHER, rule=A.LOC_DROP), entry(A.LOCATIONS, 20, campaign_id=OTHER, rule=A.LOC_TEST)]
    ok, why = check(locations(OTHER, [], [india], rule=A.LOC_DROP), state, two)
    assert not ok and "needs time to be judged" in why
    assert check(locations(OTHER, [], [india], rule=A.LOC_CROWDED), state, two)[0]     # the safety valve is not paced
    old = [entry(A.LOCATIONS, 5, campaign_id=OTHER, rule=A.LOC_DROP), entry(A.LOCATIONS, 28, campaign_id=OTHER, rule=A.LOC_TEST)]
    assert check(locations(OTHER, [], [india], rule=A.LOC_DROP), state, old)[0]        # one of them is 28 days old
    other_campaign = [entry(A.LOCATIONS, 5, campaign_id=CID, rule=A.LOC_DROP)] * 2
    assert check(locations(OTHER, [], [india], rule=A.LOC_DROP), state, other_campaign)[0]


def test_a_test_adds_candidates_only_two_at_most_and_can_be_switched_off(state):
    assert check(locations(OTHER, [2372, 2554], rule=A.LOC_TEST), state) == (True, "")
    ok, why = check(locations(OTHER, [2372, 2554, 2752], rule=A.LOC_TEST), state)
    assert not ok and "at most 2" in why
    ok, why = check(locations(OTHER, [2826], rule=A.LOC_TEST), state)   # a listed country is not a candidate
    assert not ok and "candidate_countries" in why
    ok, why = check(locations(OTHER, [2356], rule=A.LOC_TEST), state)   # India is live, and in no list
    assert not ok
    ok, why = check(locations(OTHER, [2372], [state["locations"][OTHER][1]], rule=A.LOC_TEST), state)
    assert not ok and "only adds" in why
    ok, why = check(locations(OTHER, [2372], rule=A.LOC_TEST), state, levers={**LEVERS, "country_tests": False})
    assert not ok and "country_tests is switched off" in why
    ok, why = check(locations(OTHER, [2372], rule=A.LOC_TEST), state, levers={**LEVERS, "locations": False})
    assert not ok and "locations is switched off" in why


# ---------- the tracking tag ----------

def tracking(old=URL, new=TAGGED, group=GROUP, **more):
    return act(A.TRACKING, campaign_id=CID, asset_group_id=group, old_url=old, new_url=new, **more)


def test_the_tag_is_completed_and_nothing_else_in_the_url_moves():
    assert A.tracking_tag("core_tag") == "core_tag__{loc_physical_ms}__{device}__{assetgroupid}"
    assert A.tagged_url(URL, "core_tag") == TAGGED
    assert A.tagged_url(TAGGED, "core_tag") == TAGGED                                  # already complete
    middle = "https://x.org/t?utm_campaign=core_tag&utm_source=google#top"
    assert A.tagged_url(middle, "core_tag") == (
        "https://x.org/t?utm_campaign=core_tag__{loc_physical_ms}__{device}__{assetgroupid}&utm_source=google#top")
    assert A.tagged_url(URL, "another_tag") is None                                    # not this campaign's tag
    assert A.tagged_url("https://x.org/t", "core_tag") is None                         # no tag to complete
    assert A.tagged_url("https://x.org/t?utm_campaign=core_tag&utm_campaign=core_tag", "core_tag") is None
    assert A.tagged_url("https://x.org/t?utm_campaign=core_tag_2", "core_tag") is None  # a longer name is another tag


def test_what_the_tag_writes_is_what_the_reader_reads():
    import ads_cohorts
    filled = A.tracking_tag("core_tag").replace("{loc_physical_ms}", "1023191").replace("{device}", "m") \
        .replace("{assetgroupid}", "7")
    assert ads_cohorts.parse_tag(filled) == {"tag": "core_tag", "geo": 1023191, "device": "m", "asset_group": 7}


def test_tag_change_limits(state):
    assert check(tracking(), state) == (True, "")
    ok, why = check(tracking(new=URL + "_new"), state)                                 # a renamed tag
    assert not ok and "tag completed" in why
    ok, why = check(tracking(new="https://elsewhere.org/?utm_campaign=core_tag__{loc_physical_ms}__{device}__{assetgroupid}"), state)
    assert not ok and "tag completed" in why                                           # another landing page
    ok, why = check(tracking(old=URL + "&x=1", new=TAGGED), state)
    assert not ok and "not the one the change was planned on" in why
    ok, why = check(tracking(group=555), state)
    assert not ok and "asset group" in why
    recent_change = [entry(A.TRACKING, 89, campaign_id=CID, asset_group_id=GROUP, old_url="a", new_url="b")]
    ok, why = check(tracking(), state, recent_change)
    assert not ok and "last 90 days" in why
    assert check(tracking(), state, [entry(A.TRACKING, 90, campaign_id=CID, asset_group_id=GROUP, old_url="a", new_url="b")])[0]
    assert not check(tracking(), state, levers={**LEVERS, "tracking_tag": False})[0]


def test_a_tag_change_can_be_taken_back_once_and_only_the_agents_own(state):
    state["asset_groups"][CID][0]["final_urls"] = [TAGGED]
    back = tracking(old=TAGGED, new=URL, rule=A.TAG_REVERT)
    ok, why = check(back, state)
    assert not ok and "no tag change" in why
    made = entry(A.TRACKING, 3, campaign_id=CID, asset_group_id=GROUP, old_url=URL, new_url=TAGGED)
    assert check(back, state, [made]) == (True, "")
    assert not check(tracking(old=TAGGED, new=URL + "x", rule=A.TAG_REVERT), state, [made])[0]
    reverted = entry(A.TRACKING, 1, campaign_id=CID, asset_group_id=GROUP, old_url=TAGGED, new_url=URL, rule=A.TAG_REVERT)
    assert not check(back, state, [made, reverted])[0]


# ---------- describing, applying, undoing ----------

def test_describe_reads_as_a_sentence_for_every_kind():
    lines = [
        A.describe(neg("police exam"), MANAGED),
        A.describe(neg("mensa test", "EXACT"), MANAGED),
        A.describe(act(A.PLACEMENT, kind="youtube_video", value="dQw4w9WgXcQ", label="Class 10 maths"), MANAGED),
        A.describe(budget(24.0), MANAGED),
        A.describe(act(A.PAUSE_CAMPAIGN, campaign_id=CID, rule="no_signups"), MANAGED),
        A.describe(pause(1) | {"params": {**pause(1)["params"], "label": "Headline 1"}}, MANAGED),
        A.describe(text("Test how you reason"), MANAGED),
        A.describe(act(A.LOCATIONS, campaign_id=OTHER, add=[2826], remove=[{"geo": 2356, "resource_name": "r"}],
                       names={"2826": "United Kingdom", "2356": "India"}), MANAGED),
        A.describe(tracking(), MANAGED),
        A.describe(tracking(old=TAGGED, new=URL, rule=A.TAG_REVERT), MANAGED),
    ]
    assert lines[0] == 'Blocked the search "police exam" (phrase match) on Core'
    assert lines[1] == "Blocked the search [mensa test] (exact match) on Core"
    assert "Class 10 maths" in lines[2] and "whole account" in lines[2]
    assert lines[3] == "Daily budget of Core: $30.00 to $24.00"
    assert lines[4] == "Paused the campaign Core"
    assert lines[5] == 'Paused the headline "Headline 1" on Core'
    assert lines[6] == 'Added the headline "Test how you reason" to Core'
    assert lines[7] == "Countries of Tier two: now targets United Kingdom; no longer targets India"
    assert lines[8] == ("Tracking tag of Core: each sign-up now records where the click came from, the device and "
                        "the asset group")
    assert lines[9] == "Tracking tag of Core: put back as it was"
    assert not any("\u2014" in line for line in lines)


@pytest.fixture
def calls(monkeypatch):
    """Replace the account: record what each change would have sent."""
    seen = []
    monkeypatch.setattr(A, "_client", lambda: ("client", "123"))

    def record(name, value):
        def fake(*args, **kwargs):
            seen.append((name, args[2:], kwargs))
            return value
        return fake

    for name, value in (("_campaign_criterion", "crit"), ("_account_exclusion", "excl"), ("_set_budget", "budget"),
                        ("_set_campaign_status", "campaign"), ("_asset_link", "link"), ("_add_text_asset", "newlink"),
                        ("_locations", "loc1;loc2"), ("_set_final_url", "group")):
        monkeypatch.setattr(A, name, record(name, value))
    return seen


def test_apply_sends_each_kind_to_its_own_call_and_dry_run_is_the_default(calls):
    assert A.apply(neg("police exam")) == {"ok": True, "resource_name": "crit", "error": ""}
    assert calls[-1][0] == "_campaign_criterion" and calls[-1][2]["dry_run"] is True
    A.apply(budget(24.0), dry_run=False)
    assert calls[-1] == ("_set_budget", (1, 24.0, False), {})
    A.apply(act(A.PAUSE_CAMPAIGN, campaign_id=CID, rule="no_signups"), dry_run=False)
    assert calls[-1] == ("_set_campaign_status", (CID, "PAUSED", False), {})
    A.apply(pause(3), dry_run=False)
    assert calls[-1] == ("_asset_link", (f"customers/123/assetGroupAssets/{GROUP}~3~HEADLINE",), {"status": "PAUSED", "dry_run": False})
    A.apply(locations(OTHER, [2826], [{"geo": 2356, "resource_name": "r2356"}]), dry_run=False)
    assert calls[-1] == ("_locations", (OTHER,), {"add": [2826], "remove": ["r2356"], "dry_run": False})
    A.apply(tracking(), dry_run=False)
    assert calls[-1] == ("_set_final_url", (GROUP, TAGGED, False), {})


def test_undo_reverses_each_kind(calls):
    made = lambda action, name: {**action, "result": {"resource_name": name}}  # noqa: E731
    A.undo(made(neg("police exam"), "crit"), dry_run=False)
    assert calls[-1] == ("_campaign_criterion", (), {"remove": "crit", "dry_run": False})
    A.undo(made(budget(24.0), "budget"), dry_run=False)
    assert calls[-1] == ("_set_budget", (1, 30.0, False), {})            # back to the old amount
    A.undo(made(act(A.PAUSE_CAMPAIGN, campaign_id=CID, rule="no_signups"), "c"), dry_run=False)
    assert calls[-1] == ("_set_campaign_status", (CID, "ENABLED", False), {})
    A.undo(made(text("Test how you reason"), "newlink"), dry_run=False)
    assert calls[-1] == ("_asset_link", ("newlink",), {"remove": True, "dry_run": False})
    A.undo(made(locations(OTHER, [2826], [{"geo": 2356, "resource_name": "r2356"}]), "loc1"), dry_run=False)
    assert calls[-1] == ("_locations", (OTHER,), {"add": [2356], "remove": ["loc1"], "dry_run": False})
    A.undo(made(tracking(), "group"), dry_run=False)
    assert calls[-1] == ("_set_final_url", (GROUP, URL, False), {})        # the old landing URL is back


def test_undo_refuses_what_it_cannot_find(calls):
    for action in (neg("police exam"), place("youtube_video", "dQw4w9WgXcQ"), text("Test how you reason"),
                   locations(OTHER, [2826])):
        result = A.undo({**action, "result": {"resource_name": ""}}, dry_run=False)
        assert not result["ok"] and "resource name" in result["error"]
    assert calls == []


def test_a_failed_account_call_is_reported_not_raised(monkeypatch):
    def boom():
        raise RuntimeError("no network")
    monkeypatch.setattr(A, "_client", boom)
    result = A.apply(neg("police exam"))
    assert result["ok"] is False and "no network" in result["error"]


def test_validate_does_not_change_the_state_or_the_action(state):
    before, action = copy.deepcopy(state), neg("police exam")
    kept = copy.deepcopy(action)
    check(action, state)
    assert state == before and action == kept
