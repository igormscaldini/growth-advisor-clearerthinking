"""ads_agent: the rhythm, carrying changes out inside the limits, and the report. No network, no model."""
import argparse
from datetime import date, datetime, timedelta, timezone

import pytest

import ads_actions as A
import ads_agent as G
import ads_cohorts
import ads_config

CID = next(iter(ads_config.CAMPAIGNS))
TAG = ads_config.CAMPAIGNS[CID]["tag"]
MONDAY = date(2026, 12, 21)
BARE_URL = f"https://programs.example.org/test.html?utm_source=google&utm_medium=cpc&utm_campaign={TAG}"
FULL_URL = A.tagged_url(BARE_URL, TAG)


def book(*runs):
    return {"changes": [], "runs": [{"day": d.isoformat(), "mode": m, "live": True} for d, m in runs]}


def logged(kind, days_ago, n=1, **params):
    """A change the agent made `days_ago` days before MONDAY, as the ledger holds it."""
    when = datetime(MONDAY.year, MONDAY.month, MONDAY.day, 12, tzinfo=timezone.utc) - timedelta(days=days_ago)
    return {"id": n, "when": when.isoformat(timespec="seconds"), "run": "daily", "type": kind,
            "params": {"campaign_id": CID, **params}, "reason": "Because.", "evidence": "The numbers.",
            "result": {"resource_name": "r"}, "undone": None}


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
    s["asset_groups"] = {CID: [{"id": 7, "final_urls": [BARE_URL]}, {"id": 8, "final_urls": [BARE_URL]}]}
    G._reflect(s, {"type": A.TRACKING, "params": {"campaign_id": CID, "asset_group_id": 7, "old_url": BARE_URL, "new_url": FULL_URL}})
    assert [g["final_urls"] for g in s["asset_groups"][CID]] == [[FULL_URL], [BARE_URL]]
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
    assert set(s) == {"campaigns", "negatives", "search_terms", "exclusions", "assets", "locations", "asset_groups"}
    assert s["asset_groups"] == {CID: []}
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
            "simple_check": {"ad_opened_any": 0.047, "organic_opened_any": 0.256, "ratio": 0.047 / 0.256}}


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
    assert "ONLY YOU CAN DO" in mail["text"] and "NOTES" in mail["text"]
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
    assert G.should_email(run_report(True, decisions=["A campaign I do not manage is enabled."]))
    assert G.should_email({**run_report(True), "earlier": [change()]})   # a change still owed its email


def test_prompts_fill_in_without_stray_braces():
    theme = ads_config.CAMPAIGNS[CID]["theme"]
    for prompt in (G.SEARCH_SYSTEM, G.PLACEMENT_SYSTEM):
        assert theme in prompt.format(theme=theme)
    assert "house voice" in G.TEXT_SYSTEM.format(theme=theme, voice="plain")
    assert "em dashes" in G.SUMMARY_SYSTEM


def test_the_config_is_consistent():
    tags = [c["tag"] for c in ads_config.CAMPAIGNS.values()]
    assert len(tags) == len(set(tags)), "every campaign needs its own utm_campaign tag"
    assert set(A.LEVER_OF.values()) | {"country_tests"} == set(ads_config.LEVERS), "one switch per kind of change"
    assert 0 < ads_config.TOTAL_DAILY_BUDGET_CAP <= 50, (
        "Igor's hard rule of 2026-12-24 is $50 a day for the whole account: raise it only on his word")
    for cfg in ads_config.CAMPAIGNS.values():
        date.fromisoformat(cfg["regime_start"])
        core, candidates = cfg["countries"] or [], cfg.get("candidate_countries") or []
        assert all(isinstance(g, int) for g in core + candidates)
        assert not set(core) & set(candidates), "a country is either proven or on the list to test, not both"
        assert len(set(candidates)) == len(candidates)
        assert ads_cohorts.TAG_SEP not in cfg["tag"], "the separator would cut the tag's own name"
        assert ads_cohorts.parse_tag(A.tracking_tag(cfg["tag"]))["tag"] == cfg["tag"]


# ---------- one whole run, with the account, the list and the model replaced ----------

def weak_headlines():
    make = lambda i, conv: {"asset_group_id": 7, "asset_id": i, "field_type": "HEADLINE", "status": "ENABLED",  # noqa: E731
                            "text": f"Headline {i}", "name": "", "impressions": 20000, "conversions": conv,
                            "approval": "APPROVED"}
    return [make(i, 40) for i in range(1, 7)] + [make(7, 3)]     # six at 2.0 per 1,000 and one at 0.15


def fake_ctx(today, url=FULL_URL, others=()):
    c = {"id": CID, "name": "[PMAX] Rationality Test", "status": "ENABLED", "budget": 50.0, "budget_id": 1,
         "budget_shared": False, "primary_status_reasons": [], "cfg": ads_config.CAMPAIGNS[CID], "regime": None,
         "daily": {today - timedelta(days=i): {"cost": 50.0, "clicks": 900, "impressions": 90000} for i in range(1, 30)},
         "emails": {today - timedelta(days=i): 120 for i in range(1, 30)},
         "criteria": {"locations": [], "location_targets": [], "negative_keywords": [], "excluded_user_lists": []},
         "networks": {"YOUTUBE": {"cost": 220.0}, "SEARCH": {"cost": 130.0}},
         "countries": [{"id": 2356, "name": "India", "cost": 210.0}], "search_terms": [], "placements": [],
         "assets": weak_headlines(), "asset_groups": [{"id": 7, "ad_strength": "AVERAGE", "final_urls": [url]}]}
    return {"today": today, "campaigns": {CID: c}, "all_campaigns": [c, *others], "errors": [], "exclusions": [],
            "changes": [], "country_names": {2840: "United States", 2826: "United Kingdom", 2372: "Ireland",
                                             2554: "New Zealand"}}


@pytest.fixture
def offline(monkeypatch):
    """A run with nothing real behind it: fixed account picture, no list walk, a silent model. The
    campaign starts with no country list and a complete tag, whatever ads_config.py holds today (Igor
    edits that file). A test changes the picture through asked["ctx"] and the list through asked["rows"]."""
    asked = {"text": 0, "ctx": {}, "rows": []}
    monkeypatch.setitem(ads_config.CAMPAIGNS[CID], "countries", None)
    monkeypatch.setitem(ads_config.CAMPAIGNS[CID], "candidate_countries", [])
    monkeypatch.setattr(G, "read_account", lambda today, weekly, ledger=(): fake_ctx(today, **asked["ctx"]))
    monkeypatch.setattr(G, "read_subscribers", lambda today, days=None: asked["rows"])
    monkeypatch.setattr(G, "read_countries", lambda c, rows, reading: asked.get("by_country"))
    monkeypatch.setattr(G, "judge_search_terms", lambda c: ([], "Reviewed the search terms."))
    monkeypatch.setattr(G, "judge_placements", lambda c, exclusions: ([], "", None))

    def no_text(c):
        asked["text"] += 1
        return []
    monkeypatch.setattr(G, "write_text_assets", no_text)
    monkeypatch.setattr(A, "apply", lambda action, dry_run=True: {"ok": True, "resource_name": "r1;r2", "error": ""})
    return asked


def test_a_failing_campaign_that_runs_worldwide_is_cut_back_to_its_list_and_gets_no_creative_tuning(offline, monkeypatch):
    """The countries were set two months ago and someone emptied them since. The subscribers fail the
    floor: the agent puts the listed countries back by itself, cuts no budget on top, and leaves the
    creative alone (its only per-asset signal is sign-ups from the wrong audience)."""
    monkeypatch.setitem(ads_config.CAMPAIGNS[CID], "countries", [2840, 2826])
    monkeypatch.setattr(G, "quality_reading", lambda c, rows, today: reading())
    b = book()
    b["changes"].append(logged(A.LOCATIONS, 60, add=[2840, 2826], remove=[]))
    report = G.run_cycle(MONDAY, weekly=True, creative=True, live=True, book=b)
    done = report["outcome"]["done"]
    assert [A.describe(e) for e in done] == ["Countries of [PMAX] Rationality Test: now targets United Kingdom, United States"]
    assert done[0]["params"]["rule"] == A.LOC_RESTRICT and "17% of the organic rate" in done[0]["reason"]
    assert report["decisions"] == [] and report["outcome"]["rejected"] == []
    assert len(report["held"]) == 1 and "held while its subscribers fail" in report["held"][0]
    assert report["creative_done"] is False and offline["text"] == 0
    monkeypatch.setattr(G, "write_summary", lambda facts, fallback: fallback)
    mail = G.build_report(report, b)
    assert "WHAT I CHANGED" in mail["text"] and "CONSIDERED AND NOT DONE" in mail["text"]
    assert "ONLY YOU CAN DO" not in mail["text"]
    assert "Where the money went: YouTube 63%, Search 37%." in mail["text"]


def test_a_failing_campaign_inside_its_list_loses_a_step_of_budget(offline, monkeypatch):
    """Nothing to fix in the countries (it has no list), nowhere better to send the money: $50 to $40."""
    monkeypatch.setattr(G, "quality_reading", lambda c, rows, today: reading())
    b = book()
    report = G.run_cycle(MONDAY, weekly=True, creative=False, live=True, book=b)
    assert [A.describe(e) for e in report["outcome"]["done"]] == ["Daily budget of [PMAX] Rationality Test: $50.00 to $40.00"]


def test_a_passing_campaign_gets_its_monthly_creative_step(offline, monkeypatch):
    monkeypatch.setattr(G, "quality_reading", lambda c, rows, today: {**reading(ads_cohorts.OK), "quality_ratio": 0.94})
    b = book()
    report = G.run_cycle(MONDAY, weekly=True, creative=True, live=True, book=b)
    assert report["decisions"] == [] and report["held"] == []
    assert [A.describe(e) for e in report["outcome"]["done"]] == ['Paused the headline "Headline 7" on [PMAX] Rationality Test']
    assert report["creative_done"] is True and offline["text"] == 1
    assert [e["id"] for e in b["changes"]] == [1]
    assert b["changes"][0]["reported"] is False                 # until an email names it


def test_countries_written_in_the_config_are_applied_by_the_daily_watch_and_only_once(offline, monkeypatch):
    monkeypatch.setitem(ads_config.CAMPAIGNS[CID], "countries", [2840, 2826])
    b = book()
    report = G.run_cycle(MONDAY, weekly=False, creative=False, live=True, book=b)
    done = report["outcome"]["done"]
    assert [A.describe(e) for e in done] == [
        "Countries of [PMAX] Rationality Test: now targets United Kingdom, United States"]
    assert done[0]["result"]["resource_name"] == "r1;r2"
    # Someone removes the targets again by hand: with no failing reading, the agent leaves it.
    again = G.run_cycle(MONDAY + timedelta(days=3), weekly=False, creative=False, live=True, book=b)
    assert again["outcome"] == {"done": [], "rejected": [], "failed": []}


def test_the_creative_step_waits_for_two_weeks_of_the_current_set_up_and_stays_due(offline, monkeypatch):
    """The countries were set 3 days ago: three days of asset numbers from the new audience prove
    nothing, so nothing is paused or written, and the step is not counted as done."""
    def young(today, weekly, ledger=()):
        ctx = fake_ctx(today)
        ctx["campaigns"][CID]["regime"] = today - timedelta(days=3)
        return ctx
    monkeypatch.setattr(G, "read_account", young)
    monkeypatch.setattr(G, "quality_reading", lambda c, rows, today: None)
    b = book()
    report = G.run_cycle(MONDAY, weekly=True, creative=True, live=True, book=b)
    assert report["outcome"]["done"] == [] and offline["text"] == 0 and report["creative_done"] is False
    assert len(report["held"]) == 1 and "held until the current set-up is 14 days old (it began 2026-12-18)" in report["held"][0]
    monkeypatch.setattr(G, "write_summary", lambda facts, fallback: fallback)
    text = G.build_report(report, b)["text"]
    assert "current set-up (its countries) began on 2026-12-18" in text and "CONSIDERED AND NOT DONE" in text

    def settled(today, weekly, ledger=()):
        ctx = fake_ctx(today)
        ctx["campaigns"][CID]["regime"] = today - timedelta(days=14)
        return ctx
    monkeypatch.setattr(G, "read_account", settled)
    report = G.run_cycle(MONDAY, weekly=True, creative=True, live=True, book=book())
    assert report["creative_done"] is True and len(report["outcome"]["done"]) == 1
    assert "current set-up (its countries) began" in G.build_report(report, book())["text"]   # inside the 30 days
    old = lambda today, weekly, ledger=(): _with_regime(fake_ctx(today), today - timedelta(days=45))  # noqa: E731
    monkeypatch.setattr(G, "read_account", old)
    report = G.run_cycle(MONDAY, weekly=True, creative=False, live=True, book=book())
    assert "current set-up (its countries) began" not in G.build_report(report, book())["text"]


def _with_regime(ctx, day):
    for c in ctx["campaigns"].values():
        c["regime"] = day
    return ctx


def test_a_passing_campaign_gets_two_candidate_countries_to_test(offline, monkeypatch):
    monkeypatch.setitem(ads_config.CAMPAIGNS[CID], "countries", [2840, 2826])
    monkeypatch.setitem(ads_config.CAMPAIGNS[CID], "candidate_countries", [2372, 2554, 2752])
    monkeypatch.setattr(G, "quality_reading", lambda c, rows, today: {**reading(ads_cohorts.OK), "quality_ratio": 0.94})
    live_targets = [{"geo": 2840, "resource_name": "a"}, {"geo": 2826, "resource_name": "b"}]
    # Nine in ten tags of the window name the place, so a new country could be judged on its own.
    offline["by_country"] = {"tagged": 1000, "located": 900, "coverage": 0.9, "names": {},
                             "countries": {2840: country(700, ads_cohorts.OK, 0.95), 2826: country(200, ads_cohorts.OK, 0.9)}}
    monkeypatch.setattr(G, "read_account", lambda today, weekly, ledger=(): _with_targets(fake_ctx(today), live_targets))
    b = book()
    b["changes"].append(logged(A.LOCATIONS, 60, add=[2840, 2826], remove=[]))
    report = G.run_cycle(MONDAY, weekly=True, creative=False, live=True, book=b)
    assert [A.describe(e) for e in report["outcome"]["done"]] == [
        "Countries of [PMAX] Rationality Test: now targets Ireland, New Zealand"]
    assert report["outcome"]["done"][0]["params"]["rule"] == A.LOC_TEST
    # With the switch off in ads_config.LEVERS nothing is even proposed; nor while the tags are too new.
    again = book()
    again["changes"].append(logged(A.LOCATIONS, 60, add=[2840, 2826], remove=[]))
    monkeypatch.setitem(ads_config.LEVERS, "country_tests", False)
    assert G.run_cycle(MONDAY, weekly=True, creative=False, live=True, book=again)["outcome"]["done"] == []
    monkeypatch.setitem(ads_config.LEVERS, "country_tests", True)
    offline["by_country"] = {**offline["by_country"], "coverage": 0.5}
    assert G.run_cycle(MONDAY, weekly=True, creative=False, live=True, book=again)["outcome"]["done"] == []


def _with_targets(ctx, targets):
    for c in ctx["campaigns"].values():
        c["criteria"]["location_targets"] = list(targets)
        c["criteria"]["locations"] = [x["geo"] for x in targets]
    return ctx


def test_a_bare_tag_is_completed_by_the_daily_watch_and_only_once(offline):
    offline["ctx"] = {"url": BARE_URL}
    b = book()
    report = G.run_cycle(MONDAY, weekly=False, creative=False, live=True, book=b)
    done = report["outcome"]["done"]
    assert [A.describe(e) for e in done] == [
        "Tracking tag of [PMAX] Rationality Test: each sign-up now records where the click came from, the device "
        "and the asset group"]
    assert (done[0]["params"]["old_url"], done[0]["params"]["new_url"]) == (BARE_URL, FULL_URL)
    # Someone puts the old URL back by hand: the agent does not fight over it.
    again = G.run_cycle(MONDAY + timedelta(days=1), weekly=False, creative=False, live=True, book=b)
    assert again["outcome"] == {"done": [], "rejected": [], "failed": []}


def test_a_tag_change_is_taken_back_when_google_counts_sign_ups_and_the_list_gets_none(offline):
    """The tag changed 4 days ago; Google counted 120 sign-ups a day since and beehiiv holds none."""
    b = book()
    b["changes"].append(logged(A.TRACKING, 4, asset_group_id=7, old_url=BARE_URL, new_url=FULL_URL))
    report = G.run_cycle(MONDAY, weekly=False, creative=False, live=True, book=b)
    done = report["outcome"]["done"]
    assert [A.describe(e) for e in done] == ["Tracking tag of [PMAX] Rationality Test: put back as it was"]
    assert (done[0]["params"]["old_url"], done[0]["params"]["new_url"]) == (FULL_URL, BARE_URL)
    assert "360 sign-ups counted by Google, 0 new subscribers" in done[0]["evidence"]


def test_a_working_tag_change_is_left_alone(offline):
    b = book()
    b["changes"].append(logged(A.TRACKING, 4, asset_group_id=7, old_url=BARE_URL, new_url=FULL_URL))
    arrived = sub(MONDAY - timedelta(days=2))
    arrived["cf"][ads_cohorts.CAMPAIGNS_FIELD] = f"{TAG}__1023191__m__7"     # the tag as Google fills it in
    offline["rows"] = [arrived]
    assert G.run_cycle(MONDAY, weekly=False, creative=False, live=True, book=b)["outcome"]["done"] == []


def test_the_cap_holds_when_someone_enables_another_campaign(offline, monkeypatch):
    """$50 managed plus a $15 campaign enabled by hand = $65. The agent cannot touch the other one, so
    it takes the $15 out of its own budget the same run and says who can fix the rest."""
    other = {"id": 999, "name": "Old Search", "status": "ENABLED", "budget": 15.0, "budget_id": 9, "budget_shared": False}
    offline["ctx"] = {"others": [other]}
    b = book()
    report = G.run_cycle(MONDAY, weekly=False, creative=False, live=True, book=b)
    done = report["outcome"]["done"]
    assert [A.describe(e) for e in done] == ["Daily budget of [PMAX] Rationality Test: $50.00 to $35.00"]
    assert done[0]["params"]["rule"] == A.BUDGET_CAP_RULE and "$65.00" in done[0]["evidence"]
    assert any("Old Search is enabled ($15.00 a day)" in d for d in report["decisions"])
    assert G.should_email(report)


def test_the_weekly_report_says_when_google_is_not_filling_the_tag(offline, monkeypatch):
    monkeypatch.setattr(G, "quality_reading", lambda c, rows, today: None)
    ctx_with_fill = lambda today, weekly, ledger=(): _with_fill(fake_ctx(today), {"clicks": 4000, "with_place": 0})  # noqa: E731
    monkeypatch.setattr(G, "read_account", ctx_with_fill)
    b = book()
    b["changes"].append(logged(A.TRACKING, 12, asset_group_id=7, old_url=BARE_URL, new_url=FULL_URL))
    report = G.run_cycle(MONDAY, weekly=True, creative=False, live=True, book=b)
    assert any("completed 12 days ago" in n and "only 0 of the last 7 days' 4,000 clicks" in n for n in report["notes"])
    fresh = book()
    fresh["changes"].append(logged(A.TRACKING, 3, asset_group_id=7, old_url=BARE_URL, new_url=FULL_URL))
    report = G.run_cycle(MONDAY, weekly=True, creative=False, live=True, book=fresh)
    assert not any("completed" in n for n in report["notes"])


def _with_fill(ctx, fill):
    for c in ctx["campaigns"].values():
        c["tag_fill"] = fill
    return ctx


# ---------- the hard rule: every change is emailed ----------

def run_args(**over):
    base = dict(live=True, dry_run=False, weekly=False, creative=False, daily=True, no_email=False, out=None, show=False)
    return argparse.Namespace(**{**base, **over})


@pytest.fixture
def one_change_a_run(monkeypatch):
    """cmd_run with the account replaced: every run makes one change. Returns what was saved and sent."""
    import email_transport

    seen = {"book": book(), "saved": [], "mails": [], "send_ok": True}

    def fake_cycle(today, weekly, creative, live, b):
        entry = {**change(len(b["changes"]) + 1), "reported": False}
        b["changes"].append(entry)
        return {**run_report(live, done=[entry], weekly=weekly), "held": [], "creative_done": False, "other_changes": []}

    def fake_send(subject, text, to, **kw):
        seen["mails"].append(text)
        return seen["send_ok"]

    monkeypatch.setattr(G, "account_today", lambda: MONDAY)
    monkeypatch.setattr(G, "load_book", lambda: seen["book"])
    monkeypatch.setattr(G, "save_book", lambda b, message: seen["saved"].append(message))
    monkeypatch.setattr(G, "run_cycle", fake_cycle)
    monkeypatch.setattr(G, "report_to", lambda: "someone@example.org")
    monkeypatch.setattr(email_transport, "send_or_alert", fake_send)
    return seen


def test_a_change_whose_email_failed_fails_the_run_and_rides_in_the_next_email(one_change_a_run):
    seen = one_change_a_run
    seen["send_ok"] = False
    assert G.cmd_run(run_args()) == 1                           # GitHub then emails Igor about the failed run
    assert [e["reported"] for e in seen["book"]["changes"]] == [False]
    assert len(seen["saved"]) == 1                              # the change itself is on record
    assert [e["id"] for e in G.unreported(seen["book"])] == [1]
    seen["send_ok"] = True
    assert G.cmd_run(run_args()) == 0
    assert "CHANGES FROM EARLIER RUNS THAT NO EMAIL REACHED" in seen["mails"][-1]
    assert "(change 1)" in seen["mails"][-1] and "(change 2)" in seen["mails"][-1]
    assert [e["reported"] for e in seen["book"]["changes"]] == [True, True]
    assert G.unreported(seen["book"]) == []
    assert "reported by email" in seen["saved"][-1]


def test_a_run_told_not_to_email_leaves_its_change_owed(one_change_a_run):
    seen = one_change_a_run
    assert G.cmd_run(run_args(no_email=True)) == 0
    assert seen["mails"] == [] and [e["id"] for e in G.unreported(seen["book"])] == [1]
    assert G.cmd_run(run_args(dry_run=True)) == 0               # even a dry run's email carries what is owed
    assert "(change 1)" in seen["mails"][-1] and seen["book"]["changes"][0]["reported"] is True


def test_changes_made_before_this_rule_or_in_a_dry_run_are_not_owed():
    old = change(1)                                             # no "reported" key: emailed under the old code
    dry = {**change(2), "reported": False, "dry_run": True}
    assert G.unreported({"changes": [old, dry], "runs": []}) == []


# ---------- the country lines of the report ----------

def country_card(coverage, countries):
    return {"reading": {"start": "2026-12-25", "end": "2027-01-21"}, "tag_fill": {"clicks": 4000, "with_place": 3800},
            "by_country": {"tagged": 1000, "located": int(1000 * coverage), "coverage": coverage,
                           "names": {2840: "United States", 2826: "United Kingdom", 2372: "Ireland"},
                           "countries": countries}}


def country(n, verdict, ratio=None, each=3.0, per_reader=11.0, simple=None):
    return {"ad": {"subscribers": n}, "verdict": verdict, "quality_ratio": ratio, "cost_per_new_subscriber": each,
            "cost_per_reader": per_reader, "simple_check": {"ratio": ratio if simple is None else simple}}


def test_country_lines_by_hand():
    found = {2840: country(600, ads_cohorts.OK, 0.95), 2826: country(300, ads_cohorts.FAILING, 0.31, 2.0, 25.0),
             2372: country(40, ads_cohorts.TOO_SMALL), 2554: country(9, ads_cohorts.TOO_SMALL)}
    lines = G.country_lines(country_card(0.94, found))
    assert lines[0] == ("Tag check: Google wrote the place of the click into the tag for 95% of the last 7 days' "
                        "4,000 clicks.")
    assert lines[1] == "Country by country, sign-ups 2026-12-25 to 2027-01-21 (94% of them carry the place of the click):"
    assert lines[2] == ("United States: 600 new subscribers, $3.00 each, they open at 95% of the organic rate, "
                        "$11.00 per reader (passes).")
    assert lines[3] == ("United Kingdom: 300 new subscribers, $2.00 each, they open at 31% of the organic rate, "
                        "$25.00 per reader (FAILS).")
    assert lines[4] == "Ireland: 40 new subscribers, $3.00 each (too few to judge)."
    assert lines[5] == "1 more country with under 10 subscribers each."
    assert len(lines) == 6
    doubt = G.country_lines(country_card(0.94, {2826: country(300, ads_cohorts.FAILING, 0.31, 2.0, 25.0, simple=1.1)}))
    assert doubt[2].endswith("(FAILS, but the simpler count of who opened anything does not agree, so I keep it "
                             "and look again next week).")


def test_the_tag_check_says_when_the_tag_was_completed():
    card = {"reading": None, "by_country": None, "tag_fill": {"clicks": 4000, "with_place": 400},
            "tag_since": date(2026, 12, 24)}
    assert G.country_lines(card) == [
        "Tag check: Google wrote the place of the click into the tag for 10% of the last 7 days' 4,000 clicks. "
        "The tag was completed on 2026-12-24, so clicks before that day count as unfilled."]


def test_country_lines_say_why_there_is_no_reading_yet():
    early = G.country_lines(country_card(0.4, {2840: country(600, ads_cohorts.OK, 0.95)}))
    assert len(early) == 2 and "40% of the subscribers" in early[1] and "once it is 80%" in early[1]
    none = {"reading": None, "tag_fill": None, "by_country": None}
    assert G.country_lines(none) == []
    untagged = {"reading": None, "tag_fill": {"clicks": 4000, "with_place": 0}, "by_country": None}
    assert G.country_lines(untagged) == ["Tag check: Google wrote the place of the click into the tag for 0% of the "
                                         "last 7 days' 4,000 clicks."]
