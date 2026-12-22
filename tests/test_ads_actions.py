"""ads_actions: every limit on what the Google Ads agent may change. No network: the account calls
are replaced, and `validate` is pure."""
import copy
from datetime import date, datetime, timedelta, timezone

import pytest

import ads_actions as A

TODAY = date(2026, 12, 21)
CID, OTHER, UNMANAGED = 111, 222, 999
GROUP = 7
MANAGED = {CID: {"name": "Core", "countries": None}, OTHER: {"name": "Tier two", "countries": [2840, 2826]}}
LEVERS = {lever: True for lever in A.LEVER_OF.values()}


def asset(asset_id, field_type, text="", status="ENABLED", group=GROUP):
    return {"asset_group_id": group, "asset_id": asset_id, "field_type": field_type, "status": status,
            "text": text, "name": "", "impressions": 0, "conversions": 0.0}


@pytest.fixture
def state():
    return {
        "campaigns": {
            CID: {"status": "ENABLED", "budget": 30.0, "budget_id": 1, "budget_shared": False},
            OTHER: {"status": "ENABLED", "budget": 20.0, "budget_id": 2, "budget_shared": False},
            UNMANAGED: {"status": "ENABLED", "budget": 99.0, "budget_id": 3, "budget_shared": False},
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

def budget(new, old=30.0, campaign_id=CID, budget_id=1):
    return act(A.BUDGET, campaign_id=campaign_id, budget_id=budget_id, old=old, new=new)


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


def test_the_total_budget_ignores_unmanaged_and_paused_campaigns(state):
    state["campaigns"][OTHER]["status"] = "PAUSED"
    assert check(budget(36.0), state)[0]      # 36 alone is under the cap; the $99 unmanaged one is not counted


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


def locations(campaign_id, add, remove=()):
    return act(A.LOCATIONS, campaign_id=campaign_id, add=list(add), remove=list(remove))


def test_countries_are_only_copied_from_the_config_and_only_once(state):
    extra = state["locations"][OTHER][1]
    right = locations(OTHER, [2826], [extra])
    assert check(right, state) == (True, "")
    ok, why = check(locations(CID, [2840]), state)                      # Igor listed no countries there
    assert not ok and "Igor's to set" in why
    ok, why = check(locations(OTHER, [2826, 2124], [extra]), state)     # a country the config does not hold
    assert not ok and "no longer matches" in why
    ok, why = check(locations(OTHER, [2826]), state)                    # leaves India targeted
    assert not ok and "no longer matches" in why
    ok, why = check(right, state, [entry(A.LOCATIONS, 40, campaign_id=OTHER)])
    assert not ok and "already set" in why
    assert check(right, state, [entry(A.LOCATIONS, 40, undone="2026-12-01T00:00:00+00:00", campaign_id=OTHER)])[0]
    state["locations"][OTHER] = [{"geo": 2840, "resource_name": "a"}, {"geo": 2826, "resource_name": "b"}]
    ok, why = check(locations(OTHER, []), state)
    assert not ok and "already targets exactly" in why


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
    ]
    assert lines[0] == 'Blocked the search "police exam" (phrase match) on Core'
    assert lines[1] == "Blocked the search [mensa test] (exact match) on Core"
    assert "Class 10 maths" in lines[2] and "whole account" in lines[2]
    assert lines[3] == "Daily budget of Core: $30.00 to $24.00"
    assert lines[4] == "Paused the campaign Core"
    assert lines[5] == 'Paused the headline "Headline 1" on Core'
    assert lines[6] == 'Added the headline "Test how you reason" to Core'
    assert lines[7] == "Countries of Tier two: now targets United Kingdom; no longer targets India"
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
                        ("_locations", "loc1;loc2")):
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
