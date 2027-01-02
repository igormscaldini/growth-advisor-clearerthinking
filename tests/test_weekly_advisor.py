import weekly_advisor as wa


def _week(start, **vals):
    d = {"start": start, "end": start, "errors": {}}
    d.update(vals)
    return d


def test_ratio():
    assert wa._ratio(50, 200) == 0.25
    assert wa._ratio(5, 0) is None
    assert wa._ratio(None, 10) is None


def test_flag_data_anomalies_hand_cases():
    history = [
        _week("2026-08-24", tools_finished=0, ga4_users=None, revenue_total=5000, new_subscribers=900, emails_sent=None),
        _week("2026-08-17", tools_finished=1000, ga4_users=40000, revenue_total=1000, new_subscribers=1000, emails_sent=None),
        _week("2026-08-10", tools_finished=1100, ga4_users=42000, revenue_total=1200, new_subscribers=800, emails_sent=None),
        _week("2026-08-03", tools_finished=900, ga4_users=39000, revenue_total=900, new_subscribers=950, emails_sent=None),
    ]
    flags = wa.flag_data_anomalies(history)
    text = "\n".join(flags)
    # tools finished: 0 vs prior median 1000 -> data problem flag
    assert "tools finished" in text and "exactly 0" in text and "1,000" in text
    # GA4 users missing vs prior median 40,000 -> missing flag
    assert "GA4 users is missing" in text and "40,000" in text
    # revenue 5000 vs prior median 1000 -> spike flag (5x > 3x)
    assert "total revenue is 5,000, more than 3x the prior median of 1,000" in text
    # new subscribers 900 vs median 950 -> no flag; emails_sent all None -> no flag
    assert "newsletter" not in text and "emails sent" not in text
    assert len(flags) == 3


def test_flag_data_anomalies_needs_track_record():
    assert wa.flag_data_anomalies([]) == []
    assert wa.flag_data_anomalies([_week("a", tools_finished=0), _week("b", tools_finished=500)]) == []


def test_compute_goal_progress():
    out = wa.compute_goal_progress({
        "gross_revenue_ytd_usd": 45_000, "active_subscribers": 25, "mrr_usd": None,
        "personality_test_google_position": 3.4, "avg_unique_opens_per_campaign": 86_000,
        "newsletter_subscribers": 650_000, "engaged_subscribers": 206_437,
    })
    # by hand: 45,000 / 180,000 = 25%; 86,000 / 150,000 = 57.3%; 650,000 / 1,000,000 = 65%; 206,437 / 310,000 = 66.6%
    assert out["gross_revenue_ytd_usd"] == {"current": 45_000, "target": 180_000, "progress_pct": 25.0}
    assert out["mrr_usd"] == {"current": None, "target": 10_000, "progress_pct": None}
    assert out["avg_unique_opens_per_campaign"]["progress_pct"] == 57.3
    assert out["newsletter_subscribers"]["progress_pct"] == 65.0
    assert out["engaged_subscribers"] == {"current": 206_437, "target": 310_000, "progress_pct": 66.6}
    # the two 2026 goals without a 2027 target: the value only
    assert out["active_subscribers"] == {"current": 25, "target": None}
    assert out["personality_test_google_position"] == {"current": 3.4, "target": None}
    assert set(out) == set(wa.GOAL_TARGETS) | set(wa.TRACKED_WITHOUT_TARGET)


def test_compute_goal_progress_with_nothing_read():
    out = wa.compute_goal_progress({})
    assert all(row["current"] is None for row in out.values())
    assert all(out[key]["progress_pct"] is None for key in wa.GOAL_TARGETS)
    # explicit targets: 50 of 200 = 25%, and a figure followed without a target
    assert wa.compute_goal_progress({"a": 50, "b": 7}, {"a": 200}, ("b",)) == {
        "a": {"current": 50, "target": 200, "progress_pct": 25.0}, "b": {"current": 7, "target": None}}


def test_parse_json_array():
    assert wa.parse_json_array('Here you go:\n[{"entry": "a", "category": "context"}]\nDone.') == [{"entry": "a", "category": "context"}]
    assert wa.parse_json_array("[]") == []
    assert wa.parse_json_array("no json here") == []
    assert wa.parse_json_array("[not valid") == []
    assert wa.parse_json_array('{"entry": "object not array"}') == []


def test_build_email_shape():
    history = [_week("2026-08-24")]
    subject, body = wa.build_email(history, "Solid week.\n\n1. Do X.", {})
    assert subject == "Weekly Growth Report, week of 2026-08-24"
    assert body.startswith("Hi Igor,\n\nSolid week.")
    assert wa.DASHBOARD_URL in body and "Reply to this email" in body
    assert "didn't come through" not in body

    subject, body = wa.build_email(history, "Solid week.", {"ga4": "boom", "mystery": "x"})
    assert subject == "Weekly Growth Report, week of 2026-08-24 ⚠️ PARTIAL, some sources failed"
    assert body.index("Solid week.") < body.index("didn't come through") < body.index("ga4: boom")
    assert wa.FIX_INSTRUCTIONS["ga4"] in body
    assert "mystery: x" in body
    assert "Total revenue" not in body   # the numbers fallback is only for a missing letter


def test_build_email_without_letter_leads_with_the_fix_and_carries_numbers():
    history = [_week("2026-08-24", end="2026-08-30", revenue_total=1500),
               _week("2026-08-17", revenue_total=1000)]
    goals = wa.compute_goal_progress({"active_subscribers": 25})
    subject, body = wa.build_email(history, "", {"narrative": "RuntimeError: Not logged in"}, goals)
    assert subject == "Weekly Growth Report, week of 2026-08-24 ⚠️ NO LETTER, numbers only"
    assert "PARTIAL" not in subject
    # reason and fix come first, then the numbers, then the footer
    assert (body.index("couldn't write this week's letter") < body.index("narrative: RuntimeError: Not logged in")
            < body.index(wa.FIX_INSTRUCTIONS["narrative"]) < body.index("The week of 2026-08-24 to 2026-08-30:")
            < body.index("Total revenue: $1,500") < body.index("Active paying subscribers: 25")
            < body.index(wa.DASHBOARD_URL))
    assert "didn't come through" not in body


def test_numbers_summary_hand_cases():
    history = [
        _week("2026-09-25", end="2026-10-01", revenue_total=1500.4, new_subscribers=2000, pdf_sales=None),
        _week("2026-09-18", revenue_total=1000, new_subscribers=3000, pdf_sales=4),
        _week("2026-09-11", revenue_total=2000, new_subscribers=1000, pdf_sales=None),
        _week("2026-09-04", revenue_total=3000, new_subscribers=2500, pdf_sales=6),
    ]
    goals = wa.compute_goal_progress({
        "gross_revenue_ytd_usd": 45_000, "active_subscribers": 25, "mrr_usd": None,
        "personality_test_google_position": 3.44, "avg_unique_opens_per_campaign": 86_000,
        "newsletter_subscribers": 650_000, "engaged_subscribers": 206_437,
    })
    lines = wa.numbers_summary(history, goals).split("\n")
    assert lines[0] == "The week of 2026-09-25 to 2026-10-01:"
    # median of 1000, 2000, 3000 = 2000
    assert "  Total revenue: $1,500 (week before $1,000, median of the prior 3 weeks $2,000)" in lines
    # median of 3000, 1000, 2500 = 2500
    assert "  New newsletter subscribers: 2,000 (week before 3,000, median of the prior 3 weeks 2,500)" in lines
    # missing this week; median of the two known prior values 4 and 6 = 5
    assert "  PDF sales: n/a (week before 4, median of the prior 3 weeks 5)" in lines
    # never reported at all
    assert "  GA4 users: n/a (week before n/a, median of the prior 3 weeks n/a)" in lines
    assert len([l for l in lines if "week before" in l]) == len(wa.SUMMARY_ROWS)
    assert f"  Total revenue in {wa.GOAL_YEAR}: $45,000 of $180,000 (25.0%)" in lines
    assert "  MRR: n/a of $10,000" in lines
    assert "  Newsletter subscribers: 650,000 of 1,000,000 (65.0%)" in lines
    assert "  Average unique opens per campaign: 86,000 of 150,000 (57.3%)" in lines
    assert "  Engaged subscribers: 206,437 of 310,000 (66.6%)" in lines
    # the two 2026 goals without a 2027 target follow the goals, each with its value only
    also = lines.index("Also followed (no 2027 target):")
    assert lines[also + 1:also + 3] == ["  Active paying subscribers: 25", '  Google position for "personality test": 3.4']
    assert lines.index("Goals:") < also
    assert "Data-quality flags:" not in lines   # nothing here is 0, missing-after-data or >3x


def test_numbers_summary_edge_cases():
    assert wa.numbers_summary([]) == ""
    # a single week: no comparison, no goals section when goals are not given
    text = wa.numbers_summary([_week("2026-09-25", revenue_total=10)])
    assert "  Total revenue: $10\n" in text
    assert "week before" not in text and "Goals:" not in text
    # every summary and goal key exists where the letter's data comes from
    assert {key for _, key, _ in wa.GOAL_ROWS} == set(wa.GOAL_TARGETS)
    assert {key for _, key, _ in wa.TRACKED_ROWS} == set(wa.TRACKED_WITHOUT_TARGET)
    # an anomaly (revenue 0 against a prior median of 1,000) is repeated under the numbers
    history = [_week("w4", revenue_total=0), _week("w3", revenue_total=1000),
               _week("w2", revenue_total=1000), _week("w1", revenue_total=1000)]
    assert "Data-quality flags:\n  total revenue is exactly 0 this week" in wa.numbers_summary(history)


def test_finish_and_send_exit_code_tracks_the_letter(capsys):
    history = [_week("2026-08-24")]
    assert wa.finish_and_send(history, "Solid week.", {}, dry_run=True) == 0
    assert wa.finish_and_send(history, "Solid week.", {"beehiiv": "429"}, dry_run=True) == 0
    assert wa.finish_and_send(history, "", {"narrative": "boom"}, dry_run=True) == 1
    assert "NO LETTER" in capsys.readouterr().out


def test_send_or_alert_files_the_email_in_the_inbox(monkeypatch):
    calls = []
    monkeypatch.setattr(wa.email_transport, "send_email", lambda *a, **k: calls.append((a, k)))
    assert wa.send_or_alert("Subj", "Body", "report", "Weekly growth report") is True
    (args, kwargs), = calls
    assert args[:2] == ("Subj", "Body")
    assert kwargs["to_inbox"] is True and kwargs["header_tag"] == "report"

    def down(*a, **k):
        raise RuntimeError("gmail down")

    slack = []
    monkeypatch.setattr(wa.email_transport, "send_email", down)
    monkeypatch.setattr(wa.email_transport, "slack_fallback", lambda *a: slack.append(a) or True)
    assert wa.send_or_alert("Subj", "Body", "report", "Weekly growth report") is False
    assert "gmail down" in slack[0][0] and slack[0][1] == "Weekly growth report"


def test_run_preflight_collects_raises_and_error_results():
    def boom():
        raise ValueError("token expired")

    errors = wa.run_preflight({
        "ga4_audience": lambda: {"users": 10},
        "goals_active_subscribers": lambda: 0,          # a falsy but valid answer is a pass
        "memory": lambda: "",
        "narrative": boom,
        "beehiiv": lambda: {"error": "BEEHIIV_API_KEY rejected (401)"},
    })
    assert errors == {"narrative": "ValueError: token expired", "beehiiv": "BEEHIIV_API_KEY rejected (401)"}
    assert wa.run_preflight({}) == {}


def test_preflight_checks_cover_known_fix_instructions():
    from datetime import date
    assert set(wa.preflight_checks(date(2026, 10, 1))) <= set(wa.FIX_INSTRUCTIONS)


def test_build_preflight_email():
    subject, body = wa.build_preflight_email({"narrative": "Not logged in"})
    assert subject == "Growth advisor preflight: 1 thing to fix before Friday's letter"
    assert "narrative: Not logged in" in body and wa.FIX_INSTRUCTIONS["narrative"] in body
    assert "gh workflow run weekly-advisor-email.yml -f preflight=true" in body
    subject, _ = wa.build_preflight_email({"narrative": "a", "memory": "b"})
    assert subject.startswith("Growth advisor preflight: 2 things to fix")
    # must never look like a reply to the weekly report to the reply poller
    import advisor_reply
    assert advisor_reply.SUBJECT_MATCH not in subject


def test_preflight_mode(monkeypatch, capsys):
    from datetime import date
    ref = date(2026, 10, 1)
    monkeypatch.setattr(wa, "preflight_checks", lambda r: {"narrative": lambda: "OK", "memory": lambda: "m"})
    assert wa.preflight_mode(ref, dry_run=True) == 0
    assert capsys.readouterr().out == ""            # all good: nothing to send

    def boom():
        raise RuntimeError("Claude Code: Not logged in")

    sent = []
    monkeypatch.setattr(wa, "preflight_checks", lambda r: {"narrative": boom})
    monkeypatch.setattr(wa, "send_or_alert", lambda *a: sent.append(a) or True)
    assert wa.preflight_mode(ref, dry_run=True) == 1
    assert "1 thing to fix" in capsys.readouterr().out and sent == []
    assert wa.preflight_mode(ref, dry_run=False) == 1
    assert sent[0][2] == "preflight" and "Not logged in" in sent[0][1]


def test_collect_errors_merges_and_drops_empty():
    history = [_week("w", errors={"ga4": "expired"})]
    out = wa.collect_errors(history, {"goals_mrr_usd": "bad"}, {"narrative": None, "consolidation": ""})
    assert out == {"ga4": "expired", "goals_mrr_usd": "bad"}


YEAR = wa.GOAL_YEAR   # the goals' year: the dates below are built from it, so a new year's goals do not break them


def _fake_goal_sources(monkeypatch, **override):
    """Stand-ins for every live source gather_goals reads; returns the Stripe ranges asked for."""
    import fetch_snapshot as fs
    asked = []

    def stripe(start, end):
        asked.append((start, end))
        return {"gross_usd": 2_000.0}

    # the revenue goal is read through fetch_snapshot.revenue_year_to_date, the dashboards' own function
    monkeypatch.setattr(fs, "stripe_metrics", stripe)
    monkeypatch.setattr(fs, "manual_revenue_total", lambda year: {YEAR - 1: 40_000.0, YEAR: 500.0}.get(year, 0))
    sources = {
        "stripe_active_subscriber_count": lambda: 90,
        "stripe_current_mrr": lambda: 5_000.0,
        "gsc_keyword_position": lambda keyword: {"position": 6.5},
        "beehiiv_avg_unique_opens_per_campaign": lambda: {"avg_unique_opens": 90_000, "campaigns_count": 12,
                                                          "since": "2026-12-14", "until": "2027-03-12"},
        "beehiiv_metrics": lambda start, end: {"total_subscribers": 650_000},
        "beehiiv_engaged_readers": lambda: {"engaged": 155_000, "error": None},
        **override,
    }
    for name, fn in sources.items():
        monkeypatch.setattr(wa, name, fn)
    return asked


def test_gather_goals_by_hand(monkeypatch):
    from datetime import date
    asked = _fake_goal_sources(monkeypatch)
    goals, errors = wa.gather_goals(date(YEAR, 3, 15))
    assert errors == {}
    assert asked == [(date(YEAR, 1, 1), date(YEAR, 3, 15))]
    # revenue: 2,000 of Stripe since January 1 + 500 of the year's manual lines (last year's 40,000 stay out) = 2,500 of 180,000 = 1.4%
    assert goals["gross_revenue_ytd_usd"]["current"] == 2_500.0 and goals["gross_revenue_ytd_usd"]["progress_pct"] == 1.4
    note = goals["gross_revenue_ytd_usd"]["note"]
    assert "$500.00" in note and f"{YEAR}-01-01 to {YEAR}-03-15" in note and f"Revenue of {YEAR} only" in note
    # 5,000 / 10,000, 650,000 / 1,000,000, 90,000 / 150,000, 155,000 / 310,000
    assert [goals[k]["progress_pct"] for k in ("mrr_usd", "newsletter_subscribers", "avg_unique_opens_per_campaign",
                                               "engaged_subscribers")] == [50.0, 65.0, 60.0, 50.0]
    assert goals["active_subscribers"]["current"] == 90 and goals["active_subscribers"]["target"] is None
    assert goals["personality_test_google_position"]["current"] == 6.5
    assert set(goals) == set(wa.GOAL_TARGETS) | set(wa.TRACKED_WITHOUT_TARGET)
    assert all(row.get("note") for key, row in goals.items() if key != "mrr_usd")


def test_gather_goals_on_the_last_day_of_the_year_before(monkeypatch):
    """The letter of January 1 reports on a week that ended on December 31. Nothing of the goals' year
    has happened by then: the figure is 0, not last year's money (the letter of 2027-01-01 showed the
    whole of 2026, $103,628, as 58% of the 2027 target)."""
    from datetime import date
    asked = _fake_goal_sources(monkeypatch)
    goals, errors = wa.gather_goals(date(YEAR - 1, 12, 31))
    assert errors == {}
    assert asked == []                                   # no Stripe range to ask for
    # by hand: 0 of Stripe + 0 manual; the old rule gave 2,000 + last year's 40,000 = 42,000, "23.3%" of the target
    assert goals["gross_revenue_ytd_usd"] == {"current": 0.0, "target": 180_000, "progress_pct": 0.0,
                                              "note": goals["gross_revenue_ytd_usd"]["note"]}
    note = goals["gross_revenue_ytd_usd"]["note"]
    assert f"{YEAR} had not begun on {YEAR - 1}-12-31" in note and "$0 is the true figure" in note
    # the other goals are today's values and are untouched
    assert goals["mrr_usd"]["progress_pct"] == 50.0


def test_gather_goals_after_the_goal_year_ends(monkeypatch):
    """Goals not yet replaced in the new year: the figure is the whole goal year, still against its own target."""
    from datetime import date
    asked = _fake_goal_sources(monkeypatch)
    goals, _ = wa.gather_goals(date(YEAR + 1, 1, 7))
    assert asked == [(date(YEAR, 1, 1), date(YEAR, 12, 31))]
    assert goals["gross_revenue_ytd_usd"]["current"] == 2_500.0
    assert f"{YEAR}-01-01 to {YEAR}-12-31" in goals["gross_revenue_ytd_usd"]["note"]


def test_gather_goals_revenue_source_down(monkeypatch):
    """Stripe failing leaves the revenue goal without a value (never a 0) and names the source."""
    from datetime import date
    import fetch_snapshot as fs
    _fake_goal_sources(monkeypatch)

    def down(start, end):
        raise RuntimeError("stripe is down")

    monkeypatch.setattr(fs, "stripe_metrics", down)
    goals, errors = wa.gather_goals(date(YEAR, 3, 15))
    assert errors == {"goals_gross_revenue_ytd_usd": "RuntimeError: stripe is down"}
    assert "goals_gross_revenue_ytd_usd" in wa.FIX_INSTRUCTIONS
    assert goals["gross_revenue_ytd_usd"]["current"] is None and goals["gross_revenue_ytd_usd"]["progress_pct"] is None
    assert f"Revenue of {YEAR} only" in goals["gross_revenue_ytd_usd"]["note"]


def test_gather_goals_names_each_failed_source(monkeypatch):
    from datetime import date

    def down(*args):
        raise RuntimeError("beehiiv is down")

    _fake_goal_sources(monkeypatch, beehiiv_metrics=down,
                       beehiiv_engaged_readers=lambda: {"engaged": 0, "error": "Segment 'x' not found"})
    goals, errors = wa.gather_goals(date(YEAR, 3, 15))
    assert errors == {"goals_newsletter_subscribers": "RuntimeError: beehiiv is down",
                      "goals_engaged_subscribers": "Segment 'x' not found"}
    assert all(label in wa.FIX_INSTRUCTIONS for label in errors)
    # a failed source leaves the goal without a value: a 0 would read as a collapse
    assert goals["newsletter_subscribers"] == {"current": None, "target": 1_000_000, "progress_pct": None,
                                               "note": goals["newsletter_subscribers"]["note"]}
    assert goals["engaged_subscribers"]["current"] is None and goals["engaged_subscribers"]["progress_pct"] is None
    assert goals["mrr_usd"]["progress_pct"] == 50.0


def test_manual_revenue_total_is_per_year():
    """The revenue goal of a year counts that year's manual lines only: 2026's sponsorships must not
    count toward the 2027 goal."""
    import fetch_snapshot as fs
    expected = round(sum(amt for items in fs.MANUAL_REVENUE.values() for _, amt in items), 2)
    assert wa.revenue_year_to_date is fs.revenue_year_to_date     # the letter reads the dashboards' figure
    assert fs.manual_revenue_total(2026) == expected and expected > 0
    assert fs.manual_revenue_total(2027) == round(sum(a for items in fs.MANUAL_REVENUE_2027.values() for _, a in items), 2)
    assert fs.manual_revenue_total(1999) == 0
    assert set(fs.MANUAL_REVENUE_2027) == set(fs.MANUAL_REVENUE)
    block = fs.manual_revenue_block()
    assert block["totals_by_year"] == {"2026": expected, "2027": fs.manual_revenue_total(2027)}
    # the Monetization table's lines are still those of 2026
    assert round(sum(i["amount"] for items in block["lines"].values() for i in items), 2) == expected


def test_manual_revenue_total_by_hand(monkeypatch):
    import fetch_snapshot as fs
    monkeypatch.setattr(fs, "MANUAL_REVENUE_BY_YEAR", {2030: {"A": [("x", 100.0), ("y", 50.5)], "B": []},
                                                       2031: {"A": [("z", 7.0)]}})
    assert fs.manual_revenue_total(2030) == 150.5
    assert fs.manual_revenue_total(2031) == 7.0
    assert fs.manual_revenue_total(2032) == 0


def test_revenue_year_to_date_by_hand(monkeypatch):
    """Stripe gross of the goals' year up to the day plus that year's manual lines, whatever year the day is in."""
    from datetime import date
    import fetch_snapshot as fs
    import goals
    asked = []

    def fake_stripe(start, end):
        asked.append((start, end))
        return {"gross_usd": 1234.567}

    monkeypatch.setattr(fs, "stripe_metrics", fake_stripe)
    monkeypatch.setattr(fs, "MANUAL_REVENUE_BY_YEAR", {2026: {"A": [("old", 40_000.0)]}, 2027: {"A": [("new", 500.0)]}})
    counted = {"year": 2027, "stripe_gross_usd": 1234.57, "manual_usd": 500.0, "error": None}
    assert fs.revenue_year_to_date(date(2027, 3, 15), 2027) == counted
    assert asked == [(date(2027, 1, 1), date(2027, 3, 15))]
    # the day before the year begins: nothing counts, last year's 40,000 included, and Stripe is not asked
    assert fs.revenue_year_to_date(date(2026, 12, 31), 2027) == {
        "year": 2027, "stripe_gross_usd": 0.0, "manual_usd": 0.0, "error": None}
    assert len(asked) == 1
    # the first day of the year counts that one day
    assert fs.revenue_year_to_date(date(2027, 1, 1), 2027) == counted
    assert asked[-1] == (date(2027, 1, 1), date(2027, 1, 1))
    # after the year ends: the whole year, and never the next year's days
    assert fs.revenue_year_to_date(date(2028, 1, 1), 2027) == counted
    assert asked[-1] == (date(2027, 1, 1), date(2027, 12, 31))
    # with no year given it is the goals' year, whatever the day
    assert fs.revenue_year_to_date(date(2026, 12, 31))["year"] == goals.GOAL_YEAR
    assert fs.revenue_year_to_date(date(goals.GOAL_YEAR + 3, 6, 1))["year"] == goals.GOAL_YEAR


def test_goal_year_days_by_hand():
    from datetime import date
    import goals
    assert goals.goal_year_days(date(2027, 3, 15), 2027) == (date(2027, 1, 1), date(2027, 3, 15))
    assert goals.goal_year_days(date(2027, 1, 1), 2027) == (date(2027, 1, 1), date(2027, 1, 1))
    assert goals.goal_year_days(date(2027, 12, 31), 2027) == (date(2027, 1, 1), date(2027, 12, 31))
    assert goals.goal_year_days(date(2026, 12, 31), 2027) is None          # the year has not begun
    assert goals.goal_year_days(date(2028, 2, 1), 2027) == (date(2027, 1, 1), date(2027, 12, 31))
    assert goals.goal_year_days(date(2028, 2, 29), 2028) == (date(2028, 1, 1), date(2028, 2, 29))   # a leap day
    # with no year given it is goals.GOAL_YEAR
    assert goals.goal_year_days(date(goals.GOAL_YEAR, 1, 2)) == (date(goals.GOAL_YEAR, 1, 1), date(goals.GOAL_YEAR, 1, 2))
    assert goals.goal_year_days(date(goals.GOAL_YEAR - 1, 12, 31)) is None
