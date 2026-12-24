"""ads_agent: the rhythm, carrying changes out inside the limits, and the report. No network, no model."""
from datetime import date, datetime, timedelta

import pytest

import ads_actions as A
import ads_agent as G
import ads_cohorts
import ads_config

CID = next(iter(ads_config.CAMPAIGNS))
TAG = ads_config.CAMPAIGNS[CID]["tag"]
MONDAY = date(2026, 12, 21)


def book(*runs):
    return {"changes": [], "runs": [{"day": d.isoformat(), "mode": m, "live": True} for d, m in runs]}


# ---------- the rhythm ----------

def test_weekly_cycle_runs_on_mondays_and_catches_up_after_a_skipped_one():
    assert G.due_modes(book(), MONDAY) == {"weekly": True, "creative": True}
    assert G.due_modes(book(), MONDAY + timedelta(days=1)) == {"weekly": False, "creative": False}
    last = book((MONDAY - timedelta(days=7), "weekly"))
    assert G.due_modes(last, MONDAY + timedelta(days=1))["weekly"] is True      # Monday's run never happened
    done = book((MONDAY, "weekly"), (MONDAY, "creative"))
    assert G.due_modes(done, MONDAY)["weekly"] is False                         # not twice on the same day
    assert G.due_modes(done, MONDAY + timedelta(days=1))["weekly"] is False


def test_creative_step_comes_with_the_first_weekly_cycle_in_28_days():
    recent = book((MONDAY - timedelta(days=7), "weekly"), (MONDAY - timedelta(days=21), "creative"))
    assert G.due_modes(recent, MONDAY) == {"weekly": True, "creative": False}
    old = book((MONDAY - timedelta(days=7), "weekly"), (MONDAY - timedelta(days=28), "creative"))
    assert G.due_modes(old, MONDAY) == {"weekly": True, "creative": True}


def test_a_dry_weekly_report_counts_for_the_rhythm_too():
    """In report-only mode the weekly report must still come once a week, not twice a Monday."""
    b = {"changes": [], "runs": [{"day": MONDAY.isoformat(), "mode": "weekly", "live": False}]}
    assert G.last_run(b, "weekly") == MONDAY
    assert G.due_modes(b, MONDAY)["weekly"] is False
    assert G.last_run(b, "creative") is None


def test_load_book_accepts_the_old_bare_list(monkeypatch, tmp_path):
    present = tmp_path / "ledger.json.enc"
    present.write_text("x")
    monkeypatch.setattr(A, "LEDGER_FILE", present)
    monkeypatch.setattr(A, "load_ledger", lambda: [{"id": 1}])
    assert G.load_book() == {"changes": [{"id": 1}], "runs": []}
    monkeypatch.setattr(A, "load_ledger", lambda: {"changes": [{"id": 2}], "runs": [{"day": "2026-12-21"}]})
    assert G.load_book()["runs"] == [{"day": "2026-12-21"}]
    monkeypatch.setattr(A, "LEDGER_FILE", tmp_path / "missing.enc")
    assert G.load_book() == {"changes": [], "runs": []}


# ---------- carrying changes out ----------

def state():
    return {"campaigns": {CID: {"status": "ENABLED", "budget": 50.0, "budget_id": 1, "budget_shared": False}},
            "negatives": {CID: []}, "search_terms": {CID: []}, "exclusions": [], "assets": {CID: []},
            "locations": {CID: []}}


def negatives(n):
    return [{"type": A.NEGATIVE, "params": {"campaign_id": CID, "text": f"police exam {i}", "match_type": "PHRASE"},
             "reason": "A search this page cannot answer."} for i in range(n)]


@pytest.fixture
def account(monkeypatch):
    sent = []

    def fake_apply(action, dry_run=True):
        sent.append((action["params"].get("text"), dry_run))
        if action["params"].get("text") == "police exam 3":
            return {"ok": False, "resource_name": "", "error": "Google said no"}
        return {"ok": True, "resource_name": "" if dry_run else f"crit/{len(sent)}", "error": ""}

    monkeypatch.setattr(A, "apply", fake_apply)
    return sent


def test_execute_holds_the_weekly_limit_inside_one_run(account):
    b, s = book(), state()
    out = G.execute(negatives(13), s, b, MONDAY, live=True, run="weekly")
    assert len(out["done"]) == A.LIMITS["negatives_per_week"]
    assert len(out["failed"]) == 1 and out["failed"][0]["why"] == "Google said no"
    assert len(out["rejected"]) == 2 and "this week" in out["rejected"][0]["why"]
    assert [e["id"] for e in b["changes"]] == list(range(1, 11))
    assert all(e["run"] == "weekly" and e["result"]["resource_name"] for e in b["changes"])
    assert len(s["negatives"][CID]) == 10                    # the account picture moved with the changes
    assert all(dry is False for _, dry in account)


def test_a_dry_run_validates_with_google_and_leaves_no_trace(account):
    b, s = book(), state()
    out = G.execute(negatives(2), s, b, MONDAY, live=False, run="weekly")
    assert len(out["done"]) == 2 and all(e["dry_run"] for e in out["done"])
    assert b["changes"] == []
    assert all(dry is True for _, dry in account)


def test_a_duplicate_inside_one_run_is_refused(account):
    twice = negatives(1) * 2
    out = G.execute(twice, state(), book(), MONDAY, live=True, run="weekly")
    assert len(out["done"]) == 1 and "already" in out["rejected"][0]["why"]


def test_reflect_moves_the_account_picture():
    s = state()
    s["assets"][CID] = [{"asset_group_id": 7, "asset_id": 1, "field_type": "HEADLINE", "status": "ENABLED", "text": "x"}]
    s["locations"][CID] = [{"geo": 2356, "resource_name": "r"}]
    G._reflect(s, {"type": A.BUDGET, "params": {"campaign_id": CID, "new": 45.0}})
    G._reflect(s, {"type": A.PAUSE_CAMPAIGN, "params": {"campaign_id": CID}})
    G._reflect(s, {"type": A.PLACEMENT, "params": {"kind": "youtube_video", "value": "dQw4w9WgXcQ"}})
    G._reflect(s, {"type": A.PAUSE_ASSET, "params": {"campaign_id": CID, "asset_group_id": 7, "asset_id": 1, "field_type": "HEADLINE"}})
    G._reflect(s, {"type": A.TEXT_ASSET, "params": {"campaign_id": CID, "asset_group_id": 7, "field_type": "HEADLINE", "text": "New"}})
    G._reflect(s, {"type": A.LOCATIONS, "params": {"campaign_id": CID, "add": [2840], "remove": [{"geo": 2356, "resource_name": "r"}]}})
    assert s["campaigns"][CID] == {"status": "PAUSED", "budget": 45.0, "budget_id": 1, "budget_shared": False}
    assert s["exclusions"] == [{"type": "youtube_video", "value": "dQw4w9WgXcQ"}]
    assert [a["status"] for a in s["assets"][CID]] == ["PAUSED", "ENABLED"]
    assert [x["geo"] for x in s["locations"][CID]] == [2840]


def test_validation_state_has_everything_validate_reads():
    ctx = {"all_campaigns": [{"id": CID, "status": "ENABLED", "budget": 50.0, "budget_id": 1, "budget_shared": False, "name": "n"}],
           "campaigns": {CID: {"criteria": {"negative_keywords": [{"text": "a", "match_type": "EXACT"}],
                                            "location_targets": [{"geo": 2840, "resource_name": "r"}]}}},
           "exclusions": [{"type": "YOUTUBE_VIDEO", "value": "v"}]}
    s = G.validation_state(ctx)
    assert set(s) == {"campaigns", "negatives", "search_terms", "exclusions", "assets", "locations"}
    assert s["locations"] == {CID: [{"geo": 2840, "resource_name": "r"}]}
    assert s["search_terms"] == {CID: []} and s["assets"] == {CID: []}
    move = {"type": A.LOCATIONS, "params": {"campaign_id": CID, "add": [2826], "remove": []}, "reason": "config"}
    managed = {CID: {"name": "n", "countries": [2840, 2826]}}
    assert A.validate(move, s, [], MONDAY, managed=managed)[0]


# ---------- the numbers of the report ----------

def sub(day, ad=True, status="active"):
    created = int(datetime(day.year, day.month, day.day, 12, tzinfo=ads_cohorts.ACCOUNT_TZ).timestamp())
    cf = {"Tools Tried (Pipe-Separated)": "Rationality Test"}
    if ad:
        cf[ads_cohorts.CAMPAIGNS_FIELD] = TAG
    return {"id": f"{day}-{ad}-{status}", "status": status, "created": created, "utm_channel": "api",
            "utm_campaign": "", "st": [0, 0, 0, 0], "cf": cf}


def test_week_numbers_by_hand():
    """Last 7 days = Dec 14 to 20. $50 a day is $350; 3 tagged subscribers signed up in it (a fourth
    record is an invalid address, a fifth is organic, a sixth is from the week before): $116.67 each."""
    days = [MONDAY - timedelta(days=i) for i in range(1, 15)]
    c = {"cfg": {"tag": TAG}, "daily": {d: {"cost": 50.0, "clicks": 100, "impressions": 1000} for d in days},
         "emails": {d: 9 for d in days}}
    rows = [sub(date(2026, 12, 14)), sub(date(2026, 12, 17)), sub(date(2026, 12, 20)),
            sub(date(2026, 12, 18), status="invalid"), sub(date(2026, 12, 18), ad=False), sub(date(2026, 12, 13))]
    week = G.week_numbers(c, rows, MONDAY)
    assert (week["start"], week["end"]) == (date(2026, 12, 14), date(2026, 12, 20))
    assert (week["cost"], week["clicks"], week["ads_signups"], week["new_subscribers"]) == (350.0, 700, 63, 3)
    assert week["cost_per_new"] == pytest.approx(350 / 3)
    before = G.week_numbers(c, rows, MONDAY, back=1)
    assert (before["start"], before["end"], before["new_subscribers"]) == (date(2026, 12, 7), date(2026, 12, 13), 1)
    assert G.week_numbers(c, [], MONDAY)["cost_per_new"] is None


def reading(verdict=ads_cohorts.FAILING, reached=171):
    return {"start": "2026-11-30", "end": "2026-12-14", "spend": 846.0, "verdict": verdict,
            "ad": {"subscribers": 1322, "reached": reached, "emails_received": 179, "open_rate": 0.045, "invalid_share": 0.042},
            "organic": {"subscribers": 4053}, "quality_ratio": 0.17, "expected_open_rate": 0.271,
            "ratio_interval": (0.064, 0.295), "cost_per_new_subscriber": 0.64, "cost_per_reader": 14.31,
            "simple_check": {"ad_opened_any": 0.047, "organic_opened_any": 0.256}}


def test_reading_lines_say_what_was_measured_and_on_how_many_people():
    lines = " ".join(G.reading_lines(reading()))
    assert "1,322 new subscribers for $846, $0.64 each" in lines
    assert "171 of them have been sent at least one email so far (179 emails in all)" in lines
    assert "opened 4.5% of the emails" in lines and "opened 27.1%" in lines
    assert "17% of the organic rate (95% range 6% to 30%)" in lines
    assert "FAILS the quality floor of 50%" in lines
    assert "$14.31" in lines and "5% of ad subscribers opened at least one" in lines
    assert "passes the quality floor" in " ".join(G.reading_lines(reading(ads_cohorts.OK)))
    assert "too close to the floor" in " ".join(G.reading_lines(reading(ads_cohorts.UNCERTAIN)))


def test_reading_lines_when_there_is_nothing_to_judge():
    assert "Too early" in G.reading_lines(None)[0]
    small = G.reading_lines(reading(ads_cohorts.TOO_SMALL, reached=12))
    assert len(small) == 1 and "12 have been sent an email so far" in small[0] and "I wait for 150" in small[0]
    empty = reading()
    empty["ad"]["subscribers"] = 0
    assert "No new subscriber" in G.reading_lines(empty)[0]


# ---------- the email ----------

def run_report(live, done=(), rejected=(), weekly=False, notes=(), decisions=()):
    return {"today": MONDAY, "weekly": weekly, "creative": False, "live": live, "campaigns": [],
            "notes": list(notes), "decisions": list(decisions), "model_errors": [],
            "outcome": {"done": list(done), "rejected": list(rejected), "failed": []},
            "other_changes": [{"when": "2026-12-19 10:22:01", "client": "GOOGLE_ADS_WEB_CLIENT", "campaign": "Core"}]}


def change(n=1):
    action = negatives(1)[0]
    return {"id": n, "type": action["type"], "params": action["params"], "reason": "A search <this> page cannot answer.",
            "evidence": "2 search terms cost $9.00.", "when": "2026-12-21T10:00:00+00:00"}


def test_a_live_report_lists_each_change_with_its_reason_and_number():
    mail = G.build_report(run_report(True, done=[change(7)]), book())
    assert mail["subject"] == "Google Ads agent, daily watch Dec 21: 1 change"
    assert 'Blocked the search "police exam 0" (phrase match)' in mail["text"]
    assert "Why: A search <this> page cannot answer. 2 search terms cost $9.00. (change 7)" in mail["text"]
    assert "&lt;this&gt;" in mail["html"] and "<this>" not in mail["html"]      # escaped in the HTML part
    assert "WHAT I CHANGED" in mail["text"] and "HOW TO STOP OR UNDO" in mail["text"]
    assert "CHANGES MADE BY SOMEONE ELSE" in mail["text"] and "Google Ads Web Client on Core" in mail["text"]
    assert "DRY RUN" not in mail["text"]


def test_a_dry_run_report_says_so_everywhere():
    held = [{"action": negatives(1)[0], "why": "10 negative keywords were already added this week"}]
    mail = G.build_report(run_report(False, done=[change(), change(2)], rejected=held), book())
    assert mail["subject"] == "[Dry run] Google Ads agent, daily watch Dec 21: 2 changes it would make"
    assert mail["text"].startswith("DRY RUN: nothing in the account was changed.")
    assert "WHAT I WOULD HAVE CHANGED" in mail["text"] and "(not applied: dry run)" in mail["text"]
    assert "CONSIDERED AND NOT DONE" in mail["text"] and "already added this week" in mail["text"]


def test_a_report_with_no_change_says_nothing_met_the_bar_and_never_holds_an_em_dash(monkeypatch):
    monkeypatch.setattr(G, "write_summary", lambda facts, fallback: "The week in one line \u2014 with a dash.")
    report = run_report(True, weekly=True, decisions=["Core runs worldwide \u2014 decide."], notes=["A note."])
    mail = G.build_report(report, book())
    assert mail["subject"] == "Google Ads agent, weekly report Dec 21: 0 changes"
    assert "Nothing. No change met the bar this run." in mail["text"]
    assert "YOURS TO DECIDE" in mail["text"] and "NOTES" in mail["text"]
    assert "\u2014" not in mail["text"]
    assert "The week in one line, with a dash." in mail["text"]


def test_clean_removes_dashes_and_line_breaks():
    assert G._clean("one \u2014 two\nthree \u2013 four") == "one, two three, four"
    assert G._clean("pages 3\u20135") == "pages 3\u20135"      # a range is not a dash between clauses


def test_should_email():
    assert G.should_email(run_report(True, weekly=True))
    assert G.should_email(run_report(True, done=[change()]))
    assert G.should_email(run_report(True, notes=["Yesterday's spend was high."]))
    assert not G.should_email(run_report(True))                 # a quiet daily watch stays quiet


def test_prompts_fill_in_without_stray_braces():
    theme = ads_config.CAMPAIGNS[CID]["theme"]
    for prompt in (G.SEARCH_SYSTEM, G.PLACEMENT_SYSTEM):
        assert theme in prompt.format(theme=theme)
    assert "house voice" in G.TEXT_SYSTEM.format(theme=theme, voice="plain")
    assert "em dashes" in G.SUMMARY_SYSTEM


def test_the_config_is_consistent():
    tags = [c["tag"] for c in ads_config.CAMPAIGNS.values()]
    assert len(tags) == len(set(tags)), "every campaign needs its own utm_campaign tag"
    assert set(A.LEVER_OF.values()) == set(ads_config.LEVERS), "one switch per kind of change"
    assert ads_config.TOTAL_DAILY_BUDGET_CAP > 0
    for cfg in ads_config.CAMPAIGNS.values():
        date.fromisoformat(cfg["regime_start"])
        assert cfg["countries"] is None or all(isinstance(g, int) for g in cfg["countries"])


# ---------- one whole run, with the account, the list and the model replaced ----------

def weak_headlines():
    make = lambda i, conv: {"asset_group_id": 7, "asset_id": i, "field_type": "HEADLINE", "status": "ENABLED",  # noqa: E731
                            "text": f"Headline {i}", "name": "", "impressions": 20000, "conversions": conv,
                            "approval": "APPROVED"}
    return [make(i, 40) for i in range(1, 7)] + [make(7, 3)]     # six at 2.0 per 1,000 and one at 0.15


def fake_ctx(today):
    c = {"id": CID, "name": "[PMAX] Rationality Test", "status": "ENABLED", "budget": 50.0, "budget_id": 1,
         "budget_shared": False, "primary_status_reasons": [], "cfg": ads_config.CAMPAIGNS[CID],
         "daily": {today - timedelta(days=i): {"cost": 50.0, "clicks": 900, "impressions": 90000} for i in range(1, 30)},
         "emails": {today - timedelta(days=i): 120 for i in range(1, 30)},
         "criteria": {"locations": [], "location_targets": [], "negative_keywords": [], "excluded_user_lists": []},
         "networks": {"YOUTUBE": {"cost": 220.0}, "SEARCH": {"cost": 130.0}},
         "countries": [{"name": "India", "cost": 210.0}], "search_terms": [], "placements": [],
         "assets": weak_headlines(), "asset_groups": [{"ad_strength": "AVERAGE"}]}
    return {"today": today, "campaigns": {CID: c}, "all_campaigns": [c], "errors": [], "exclusions": [],
            "changes": [], "country_names": {2840: "United States", 2826: "United Kingdom"}}


@pytest.fixture
def offline(monkeypatch):
    """A run with nothing real behind it: fixed account picture, no list walk, a silent model. The
    campaign starts with no country list, whatever ads_config.py holds today (Igor edits that file)."""
    asked = {"text": 0}
    monkeypatch.setitem(ads_config.CAMPAIGNS[CID], "countries", None)
    monkeypatch.setattr(G, "read_account", lambda today, weekly: fake_ctx(today))
    monkeypatch.setattr(G, "read_subscribers", lambda today: [])
    monkeypatch.setattr(G, "judge_search_terms", lambda c: ([], "Reviewed the search terms."))
    monkeypatch.setattr(G, "judge_placements", lambda c, exclusions: ([], "", None))

    def no_text(c):
        asked["text"] += 1
        return []
    monkeypatch.setattr(G, "write_text_assets", no_text)
    monkeypatch.setattr(A, "apply", lambda action, dry_run=True: {"ok": True, "resource_name": "r1;r2", "error": ""})
    return asked


def test_a_failing_worldwide_campaign_gets_one_question_and_no_creative_tuning(offline, monkeypatch):
    monkeypatch.setattr(G, "quality_reading", lambda c, rows, today: reading())
    b = book()
    report = G.run_cycle(MONDAY, weekly=True, creative=True, live=True, book=b)
    assert len(report["decisions"]) == 1 and "no country targets" in report["decisions"][0]
    assert report["outcome"]["done"] == [] and b["changes"] == []          # the weak headline was left alone
    assert len(report["held"]) == 1 and "held while its subscribers fail" in report["held"][0]
    assert report["creative_done"] is False and offline["text"] == 0
    monkeypatch.setattr(G, "write_summary", lambda facts, fallback: fallback)
    mail = G.build_report(report, b)
    assert "YOURS TO DECIDE" in mail["text"] and "CONSIDERED AND NOT DONE" in mail["text"]
    assert "Where the money went: YouTube 63%, Search 37%." in mail["text"]


def test_a_passing_campaign_gets_its_monthly_creative_step(offline, monkeypatch):
    monkeypatch.setattr(G, "quality_reading", lambda c, rows, today: {**reading(ads_cohorts.OK), "quality_ratio": 0.94})
    b = book()
    report = G.run_cycle(MONDAY, weekly=True, creative=True, live=True, book=b)
    assert report["decisions"] == [] and report["held"] == []
    assert [A.describe(e) for e in report["outcome"]["done"]] == ['Paused the headline "Headline 7" on [PMAX] Rationality Test']
    assert report["creative_done"] is True and offline["text"] == 1
    assert [e["id"] for e in b["changes"]] == [1]


def test_countries_written_in_the_config_are_applied_by_the_daily_watch_and_only_once(offline, monkeypatch):
    monkeypatch.setitem(ads_config.CAMPAIGNS[CID], "countries", [2840, 2826])
    b = book()
    report = G.run_cycle(MONDAY, weekly=False, creative=False, live=True, book=b)
    done = report["outcome"]["done"]
    assert [A.describe(e) for e in done] == [
        "Countries of [PMAX] Rationality Test: now targets United Kingdom, United States"]
    assert done[0]["result"]["resource_name"] == "r1;r2"
    # Someone removes the targets again by hand: the agent reports it and leaves it.
    again = G.run_cycle(MONDAY + timedelta(days=3), weekly=False, creative=False, live=True, book=b)
    assert again["outcome"]["done"] == []
    assert "someone's own change" in again["outcome"]["rejected"][0]["why"]
