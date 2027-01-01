"""Tests for reports/year_review_2026_src/analysis.py: hand-worked cases for every rule, then two
realistic synthetic subscriber lists in the shape of a real beehiiv walk (one built so that no source
differs, one built so that one source opens half as often), and an independent recount."""
import importlib.util
import random
from datetime import datetime, timezone
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "reports" / "year_review_2026_src"
spec = importlib.util.spec_from_file_location("year_review_2026_analysis", SRC / "analysis.py")
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)
R = A.rules


def ts(month, day, hour=12):
    return int(datetime(2026, month, day, hour, tzinfo=timezone.utc).timestamp())


# ---------- sponsorships ----------

def test_billable_by_hand():
    assert A.billable(25, 200_000) == 5000.00            # 200 thousands x $25
    assert A.billable(25, 200_000, cap=4000) == 4000.00  # held to the cap
    assert A.billable(18, 177_256, cap=3500) == 3190.61  # 177.256 x 18 = 3,190.608, under the cap
    assert A.billable(20, 0) == 0.0
    with pytest.raises(ValueError):
        A.billable(25, -1)


def test_non_email_views_leaves_out_every_email_session():
    rows = [
        {"source": "clearerthinking.beehiiv.com", "medium": "newsletter", "views": 492},  # our email
        {"source": "newsletter", "medium": "email", "views": 13},                         # our email, tagged
        {"source": "smartrdaily", "medium": "newsletter", "views": 60},                   # someone else's email
        {"source": "mail.google.com", "medium": "referral", "views": 3},                  # webmail click
        {"source": "(direct)", "medium": "(none)", "views": 174},
        {"source": "google", "medium": "organic", "views": 20},
        {"source": "refind.com", "medium": "referral", "views": 5},
    ]
    assert A.non_email_views(rows) == 174 + 20 + 5
    assert A.non_email_views([]) == 0


def test_deal_capped_per_week_by_hand():
    deal = {"sponsor": "X", "rate_cpm": 25, "week_cap": 5000, "deal_cap": None, "weeks": [
        {"label": "w1", "newsletter": 230_000, "blog": 200, "youtube": 5_000},   # 235,200 -> 5,880 -> cap 5,000
        {"label": "w2", "newsletter": 150_000, "podcast": 4_000, "estimated": ["podcast"]},  # 154,000 -> 3,850
    ]}
    out = A.deal_estimate(deal)
    assert [w["amount"] for w in out["weeks"]] == [5000.00, 3850.00]
    assert out["amount"] == 8850.00
    assert out["uncapped"] == 5880.00 + 3850.00
    assert out["capped"] is True
    assert out["impressions"] == 235_200 + 154_000
    assert out["by_channel"] == {"newsletter": 380_000, "blog": 200, "podcast": 4_000, "youtube": 5_000}
    assert out["weeks"][1]["estimated"] == ["podcast"]
    # the same deal with a cap on the whole agreement as well: 8,850 held to 8,000
    assert A.deal_estimate({**deal, "deal_cap": 8000})["amount"] == 8000.00


def test_deal_capped_as_a_whole_by_hand():
    deal = {"sponsor": "Y", "rate_cpm": 20, "week_cap": None, "deal_cap": 5000, "weeks": [
        {"label": "a", "newsletter": 225_000},   # 4,500
        {"label": "b", "podcast": 40_000},       # 800 -> total 5,300, held to 5,000
    ]}
    out = A.deal_estimate(deal)
    assert [w["amount"] for w in out["weeks"]] == [4500.00, 800.00]   # weeks shown uncapped
    assert out["amount"] == 5000.00 and out["uncapped"] == 5300.00 and out["capped"] is True
    uncapped = A.deal_estimate({**deal, "deal_cap": None})
    assert uncapped["amount"] == 5300.00 and uncapped["capped"] is False


TERMS = {"podcast_estimate_per_episode": 3000, "deals": [{
    "sponsor": "Z", "rate_cpm": 10, "week_cap": 1500, "deal_cap": None, "weeks": [
        {"label": "first", "posts": ["p1", "p2"], "blog_slug": "one", "youtube": "v1",
         "podcast": {"downloads": 2500}},
        {"label": "second", "posts": ["p3"], "blog_slug": "two", "podcast": {"downloads": None},
         "newsletter_estimate_from_week": "first", "blog_estimate_from_week": "first"},
        {"label": "podcast only", "posts": [], "podcast": {"downloads": None}},
    ]}]}
OPENS = {"p1": 40_000, "p2": 60_000, "p3": 7_000}
VIEWS = {"one": [{"source": "google", "medium": "organic", "views": 300},
                 {"source": "clearerthinking.beehiiv.com", "medium": "newsletter", "views": 900}],
         "two": [{"source": "(direct)", "medium": "(none)", "views": 40}]}


def test_week_impressions_by_hand():
    first = A.week_impressions(TERMS["deals"][0]["weeks"][0], OPENS, VIEWS, {"v1": 12_000}, 3000, {})
    assert first == {"label": "first", "estimated": [], "newsletter": 100_000, "blog": 300, "podcast": 2500, "youtube": 12_000}
    second = A.week_impressions(TERMS["deals"][0]["weeks"][1], OPENS, VIEWS, {}, 3000, {"first": first})
    assert second["newsletter"] == 100_000 and second["newsletter_so_far"] == 7_000   # the earlier week stands in
    assert second["blog"] == 300 and second["blog_so_far"] == 40
    assert second["podcast"] == 3000 and second["youtube"] == 0
    assert second["estimated"] == ["newsletter", "blog", "podcast"]
    third = A.week_impressions(TERMS["deals"][0]["weeks"][2], OPENS, VIEWS, {}, 3000, {})
    assert (third["newsletter"], third["blog"], third["podcast"], third["estimated"]) == (0, 0, 3000, ["podcast"])


def test_estimate_deals_by_hand():
    (deal,) = A.estimate_deals(TERMS, OPENS, VIEWS, {"v1": 12_000})
    # first: 100,000 + 300 + 2,500 + 12,000 = 114,800 -> $1,148; second: 100,000 + 300 + 3,000 = 103,300 -> $1,033;
    # podcast only: 3,000 -> $30. No week reaches the $1,500 cap.
    assert [w["impressions"] for w in deal["weeks"]] == [114_800, 103_300, 3_000]
    assert [w["amount"] for w in deal["weeks"]] == [1148.00, 1033.00, 30.00]
    assert deal["amount"] == 2211.00 and deal["capped"] is False
    capped = A.estimate_deals({**TERMS, "deals": [{**TERMS["deals"][0], "week_cap": 1100}]}, OPENS, VIEWS, {"v1": 12_000})[0]
    assert [w["amount"] for w in capped["weeks"]] == [1100.00, 1033.00, 30.00] and capped["capped"] is True


# ---------- revenue ----------

def test_revenue_lines_by_hand():
    stripe = {"subscriptions": 40_000.0, "pdf": 3_000.0, "cognitive": 5_000.0, "tips": 30.0, "other": 970.0}
    lines = A.revenue_lines(stripe, navigator_share=0.8, manual={"Content sponsorships": 40_000.0, "MLA": 11_000.0})
    by = {r["line"]: r for r in lines}
    assert by["CT+ Navigator (coaching)"]["amount"] == 32_000.00
    assert by["CT+ Explorer and Supporter"]["amount"] == 8_000.00
    assert by["Other Stripe (donations, deck, tips)"]["amount"] == 1_000.00
    total = sum(r["amount"] for r in lines)
    assert total == 100_000.00                      # 40k + 3k + 5k + 1k + 40k + 11k
    assert by["Content sponsorships"]["share"] == 0.4
    assert lines[0]["amount"] >= lines[1]["amount"] >= lines[-1]["amount"]
    assert sum(r["share"] for r in lines) == pytest.approx(1.0, abs=1e-3)
    with pytest.raises(ValueError):
        A.revenue_lines(stripe, 1.2, {})


def test_group_lines_by_hand_and_refuses_to_drop_a_line():
    lines = [{"line": "a", "amount": 60.0}, {"line": "b", "amount": 30.0}, {"line": "c", "amount": 10.0}]
    groups = A.group_lines(lines, {"big": ["a"], "rest": ["b", "c"]})
    assert groups == [{"group": "big", "amount": 60.0, "share": 0.6}, {"group": "rest", "amount": 40.0, "share": 0.4}]
    with pytest.raises(ValueError):
        A.group_lines(lines, {"big": ["a"], "rest": ["b"]})


def test_month_end_values_by_hand():
    history = [{"date": "2026-01-01", "mrr": 10.0}, {"date": "2026-01-31", "mrr": 20.0},
               {"date": "2026-02-01", "mrr": 25.0}, {"date": "2026-02-28", "mrr": 15.0}, {"date": "2026-03-01", "mrr": 40.0}]
    assert A.month_end_values(history) == [10.0, 20.0, 15.0, 40.0]   # Jan 1, end of Jan, end of Feb, latest day of Mar
    assert A.month_end_values([]) == []


def test_navigator_share_by_hand():
    products = [{"product": "Clearer Thinking Plus - Navigator", "revenue": 600.0},
                {"product": "Clearer Thinking Plus - Navigator (4 Monthly Coaching Sessions)", "revenue": 200.0},
                {"product": "Clearer Thinking Plus - Explorer", "revenue": 150.0},
                {"product": "Clearer Thinking Supporter", "revenue": 50.0}]
    assert A.navigator_share(products) == 0.8
    assert A.navigator_share([]) == 0.0


# ---------- goals ----------

def test_goal_targets_reads_the_numbered_headlines():
    text = """# Goals

## Targets

1. **$120,000 gross revenue**
   - Source: Stripe, 5,000 charges
2. **100 active Stripe subscribers**
3. **#1 Google ranking for the keyword "personality test"**
4. **100,000 average unique opens per campaign**
5. **$5,000 MRR** _(provisional)_
"""
    assert [n for _, n in A.goal_targets(text)] == [120_000.0, 100.0, 1.0, 100_000.0, 5_000.0]
    assert A.goal_targets(text)[2][0].startswith("#1 Google ranking")
    assert A.goal_targets("no targets here") == []


def test_goals_section_by_hand():
    text = """# Goals

## 2027 targets

1. **$180,000 total revenue**
2. **$10,000 MRR**

### A sub-heading stays inside its section

- not a target

## 2026 targets and how the year ended

1. **$120,000 gross revenue**
   - Result: $106,653
2. **100 active Stripe subscribers**

## Notes

3. **999 of something else**
"""
    assert [n for _, n in A.goal_targets(A.goals_section(text, 2026))] == [120_000.0, 100.0]
    assert [n for _, n in A.goal_targets(A.goals_section(text, 2027))] == [180_000.0, 10_000.0]
    assert "sub-heading" in A.goals_section(text, 2027) and "999" not in A.goals_section(text, 2026)
    assert A.goals_section(text, 2025) == "" and A.goals_section("", 2026) == ""
    # a section that closes the file runs to its end
    assert [n for _, n in A.goal_targets(A.goals_section("## 2026 goals\n1. **7 things**\n", 2026))] == [7.0]


def test_goal_targets_of_the_real_goals_file():
    """The deck reads the 2026 targets from their own section of GOALS.md, in this order; the working
    goals of 2027 above them must not leak in."""
    text = (A.ROOT / "GOALS.md").read_text()
    assert [n for _, n in A.goal_targets(A.goals_section(text, 2026))] == [120_000.0, 100.0, 1.0, 100_000.0, 5_000.0, 200_000.0]
    heads = [h for h, _ in A.goal_targets(A.goals_section(text, 2026))]
    assert "revenue" in heads[0] and "subscribers" in heads[1] and "personality test" in heads[2]
    assert "opens" in heads[3] and "MRR" in heads[4] and "engaged" in heads[5]
    assert [n for _, n in A.goal_targets(A.goals_section(text, 2027))] == [180_000.0, 10_000.0, 1_000_000.0, 150_000.0, 310_000.0]


def test_goal_row_by_hand():
    assert A.goal_row("Revenue", 120_000, 108_000, "$") == {
        "goal": "Revenue", "target": 120_000, "actual": 108_000, "unit": "$", "progress": 0.9, "met": False}
    assert A.goal_row("MRR", 5_000, 5_205.6)["met"] is True
    rank = A.goal_row("Rank", 1, 4, lower_is_better=True)
    assert rank["progress"] == 0.25 and rank["met"] is False
    assert A.goal_row("Rank", 1, 1, lower_is_better=True)["met"] is True


# ---------- subscribers: hand-worked ----------

NOW = ts(12, 31)


def rec(i, source, status="active", received=10, opened=0, created=None):
    return {"id": f"s{i}", "status": status, "created": created or ts(6, 1), "source": source,
            "received": received, "opened": opened}


def test_by_source_first_hand_worked_list():
    recs = [
        rec(1, A.TOOLS, opened=5),                       # reader (50%)
        rec(2, A.TOOLS, opened=3),                       # reader (exactly 30%)
        rec(3, A.TOOLS, opened=2),                       # opens, under 30%
        rec(4, A.TOOLS, opened=0),                       # never opened
        rec(5, A.TOOLS, status="inactive", opened=4),    # left; stats still count in the open rate
        rec(6, A.TOOLS, status="invalid"),               # never a subscriber: ignored
        rec(7, A.STUDY, received=3, opened=3),           # too few emails to judge: not a reader, not in the rate
        rec(8, A.STUDY, opened=1),
        rec(9, None, opened=9),                          # December 2025 backlog: not 2026 intake
    ]
    rows = {r["source"]: r for r in A.by_source(recs, NOW)}
    tools, study = rows[A.TOOLS], rows[A.STUDY]
    assert tools["signups"] == 5 and study["signups"] == 2
    assert tools["share"] == round(5 / 7, 4)
    assert tools["active"] == 4 and tools["still_pct"] == 0.8
    assert tools["open_rate"] == round(14 / 50, 4)            # (5+3+2+0+4) / (5 x 10)
    assert tools["settled"] == 5
    assert tools["readers_per_100"] == 40.0                   # 2 of 5
    assert tools["never_opened_per_100"] == 20.0              # 1 of 5
    assert tools["left_per_100"] == 20.0                      # 1 of 5
    assert study["open_rate"] == 0.1                          # only the one with 10 emails: 1 / 10
    assert study["readers_per_100"] == 0.0 and study["still_pct"] == 1.0 and study["left_per_100"] == 0.0
    assert A.all_sources(list(rows.values())) == {"signups": 7, "active": 6, "still_pct": round(6 / 7, 4),
                                                  "settled": 7, "readers": 2, "readers_per_100": 28.6}


def test_by_source_second_hand_worked_list_deleted_and_too_new_records():
    now = [rec(1, A.ADS, opened=10), rec(2, A.ADS, status="inactive", received=2, opened=0),
           rec(5, A.ADS, opened=9, created=ts(12, 10)),      # 21 days old: counted, not yet judged
           rec(6, A.ADS, opened=6, created=NOW - 60 * A.DAY)]  # exactly 60 days old: judged
    old = [rec(1, A.ADS, opened=8), rec(3, A.ADS, opened=0), rec(4, A.PARTNERS, opened=6)]
    merged = A.add_deleted(now, old)
    assert [(r["id"], r["status"]) for r in merged] == [("s1", "active"), ("s2", "inactive"), ("s5", "active"),
                                                        ("s6", "active"), ("s3", A.GONE), ("s4", A.GONE)]
    assert merged[0]["opened"] == 10                          # the newer record wins
    rows = {r["source"]: r for r in A.by_source(merged, NOW)}
    ads = rows[A.ADS]
    assert ads["signups"] == 5 and ads["active"] == 3
    assert ads["still_pct"] == 0.6
    assert ads["open_rate"] == round(25 / 40, 4)              # (10 + 9 + 6 + 0) / 40; the 2-email record is left out
    assert ads["settled"] == 4                                # s5 is too new
    assert ads["readers_per_100"] == 50.0                     # s1 and s6 of 4
    assert ads["left_per_100"] == 50.0                        # s2 (left) and s3 (deleted) of 4
    assert rows[A.PARTNERS]["still_pct"] == 0.0 and rows[A.PARTNERS]["open_rate"] == 0.6
    assert A.by_source([], NOW) == []
    only_new = A.by_source([rec(1, A.ADS, opened=5, created=ts(12, 20))], NOW)[0]
    assert only_new["settled"] == 0 and only_new["readers_per_100"] is None


def test_by_month_by_hand():
    recs = [rec(1, A.TOOLS, created=ts(3, 31, 23)), rec(2, A.TOOLS, created=ts(4, 1, 0)), rec(3, A.STUDY, created=ts(4, 2)),
            rec(4, A.TOOLS, status="pending", created=ts(4, 3)), rec(5, None, created=ts(1, 1, 1))]
    assert A.by_month(recs) == {"2026-03": {A.TOOLS: 1}, "2026-04": {A.TOOLS: 1, A.STUDY: 1}}


# ---------- subscribers: realistic synthetic walks ----------

def raw_row(i, kind, rng, open_probability):
    """A row shaped like beehiiv_walk.slim's output, for one of four kinds of sign-up."""
    created = ts(rng.choice([5, 6, 7, 8, 9]), rng.randint(1, 28))
    received = rng.randint(4, 40)
    opened = sum(rng.random() < open_probability for _ in range(received))
    row = {"id": f"sub_{i}", "status": "active" if rng.random() < 0.8 else "inactive", "created": created,
           "utm_source": "direct", "utm_medium": "", "utm_channel": "api", "utm_campaign": "",
           "referring_site": "", "subscription_tier": "free", "st": [received, received, opened, 0], "cf": {}}
    if kind == "study":
        row["cf"] = {R.TOOLS_FIELD: "Who Attracts You|Ultimate Personality Test", R.MEDIA_FIELD: "(none),(none)",
                     R.DATING_FIELD: True}
    elif kind == "tools":
        row["cf"] = {R.TOOLS_FIELD: "Ultimate Personality Test", R.MEDIA_FIELD: "(none)"}
    elif kind == "ads":
        row["cf"] = {R.TOOLS_FIELD: "How Rational Are You, Really?", R.MEDIA_FIELD: "cpc"}
        row["utm_medium"] = "cpc"
    elif kind == "leaf":
        row["utm_channel"] = "import"
        row["cf"] = {R.LEAF_FIELD: True}
    return row


def synthetic_walk(rates: dict, n_each: int = 1500, seed: int = 7) -> list:
    rng = random.Random(seed)
    rows = [raw_row(f"{kind}{i}", kind, rng, p) for kind, p in rates.items() for i in range(n_each)]
    rng.shuffle(rows)
    return rows


def test_realistic_rows_land_in_the_right_source():
    rows = synthetic_walk({"study": 0.3, "tools": 0.3, "ads": 0.3, "leaf": 0.3}, n_each=50)
    counts = {}
    for row in rows:
        kind = row["id"].split("_")[1].rstrip("0123456789")
        counts.setdefault(kind, set()).add(A.source_of(row))
    assert counts == {"study": {A.STUDY}, "tools": {A.TOOLS}, "ads": {A.ADS}, "leaf": {A.PARTNERS}}


def test_null_walk_shows_no_difference_between_sources():
    rows = synthetic_walk({"study": 0.3, "tools": 0.3, "ads": 0.3, "leaf": 0.3})
    out = A.by_source([A.compact(r) for r in rows], NOW)
    rates = [r["open_rate"] for r in out]
    assert len(out) == 4 and all(r["signups"] == 1500 for r in out)
    assert max(rates) - min(rates) < 0.02            # every source built at 30%
    assert all(abs(r - 0.30) < 0.015 for r in rates)
    assert max(r["still_pct"] for r in out) - min(r["still_pct"] for r in out) < 0.06


def test_positive_walk_finds_the_source_built_to_open_half_as_often():
    rows = synthetic_walk({"study": 0.15, "tools": 0.30, "ads": 0.30, "leaf": 0.30})
    out = {r["source"]: r for r in A.by_source([A.compact(r) for r in rows], NOW)}
    assert out[A.STUDY]["open_rate"] == pytest.approx(0.15, abs=0.015)
    assert out[A.TOOLS]["open_rate"] == pytest.approx(0.30, abs=0.015)
    assert out[A.STUDY]["open_rate"] / out[A.TOOLS]["open_rate"] == pytest.approx(0.5, abs=0.06)
    assert out[A.STUDY]["readers_per_100"] < out[A.TOOLS]["readers_per_100"] / 2


def test_independent_recount_agrees_on_a_realistic_walk():
    """The simplest other way to get the same table: one pass with plain dicts over the raw rows,
    written without the module's helpers."""
    rows = synthetic_walk({"study": 0.2, "tools": 0.35, "ads": 0.25, "leaf": 0.4}, n_each=700, seed=11)
    kind_to_source = {"study": A.STUDY, "tools": A.TOOLS, "ads": A.ADS, "leaf": A.PARTNERS}
    recount = {}
    for row in rows:
        source = kind_to_source[row["id"].split("_")[1].rstrip("0123456789")]
        c = recount.setdefault(source, {"n": 0, "active": 0, "received": 0, "opened": 0})
        c["n"] += 1
        c["active"] += row["status"] == "active"
        c["received"] += row["st"][1]
        c["opened"] += row["st"][2]
    for r in A.by_source([A.compact(x) for x in rows], NOW):
        c = recount[r["source"]]
        assert r["signups"] == c["n"]
        assert r["still_pct"] == round(c["active"] / c["n"], 4)
        assert r["open_rate"] == round(c["opened"] / c["received"], 4)


# ---------- subscribers: sign-ups by tool, paid and organic ----------

def tool_row(i, created, tools=None, old=None, media=None, medium="", mla=None, channel="api", status="active", **flags):
    """A raw walk row with only the fields the per-tool count reads."""
    cf = dict(flags)
    for field, value in ((R.TOOLS_FIELD, tools), (R.OLD_TOOLS_FIELD, old), (R.MEDIA_FIELD, media), (R.MLA_FIELD, mla)):
        if value is not None:
            cf[field] = value
    return {"id": f"sub_{i}", "status": status, "created": created, "utm_source": "direct", "utm_medium": medium,
            "utm_channel": channel, "utm_campaign": "", "st": [5, 5, 1, 0], "cf": cf}


def test_tool_key_by_hand():
    assert A.tool_key("The Ultimate Personality Test") == A.tool_key("ultimate personality test") == "ultimate personality test"
    assert A.tool_key("How Rational Are You, Really?") == A.tool_key("how_rational_are_you_really") == "how rational are you really"
    assert A.tool_key("World's Biggest Problems Quiz") == A.tool_key("worlds_biggest_problems_quiz") == "worlds biggest problems quiz"
    assert A.tool_key("Life-Changing Questions") == "life changing questions"
    assert A.tool_key("can_you_guess_which_charities_work") == A.tool_key("Charity Effectiveness") == "charity effectiveness"
    assert A.tool_key("Theory of Mind") == "theory of mind"          # only a whole leading "the" is dropped
    assert A.tool_key(" ?? ") == ""


def test_signup_tool_by_period():
    upt = "ultimate personality test"
    # from March 31: the first entry of the ordered list, whatever came after
    assert A.signup_tool(tool_row(1, ts(4, 2), tools="The Ultimate Personality Test|Who Attracts You")) == upt
    assert A.signup_tool(tool_row(2, ts(4, 2), tools="|Unique Traits Test")) == "unique traits test"     # leading-separator bug
    # March 10 to 31: the older field, not the list a later visit wrote
    assert A.signup_tool(tool_row(3, ts(3, 15), old=["unique traits test", "imposter syndrome"], tools="Who Attracts You")) == "unique traits test"
    assert A.signup_tool(tool_row(4, ts(3, 15), tools="Who Attracts You")) is None
    # before March 10: an uploaded sign-up, the tool on it is a later visit
    assert A.signup_tool(tool_row(5, ts(2, 10), tools="The Ultimate Personality Test", old=["philosophical beliefs"], channel="import")) is None
    # a partner-branded page names its tool in the tag, at any date; the first tag counts
    assert A.signup_tool(tool_row(6, ts(1, 20), mla="bluedot_impact___artificial_intelligence_quiz")) == "artificial intelligence quiz"
    assert A.signup_tool(tool_row(7, ts(9, 1), mla="ace___worlds_biggest_problems_quiz,farmkind___worlds_biggest_problems_quiz")) == "worlds biggest problems quiz"
    # the study's opt-in with no tool belongs to the study
    assert A.signup_tool(tool_row(8, ts(9, 1), **{R.DATING_FIELD: True})) == "who attracts you"
    # a Leaf batch or a recommendation did not come through a tool, whatever was tried later
    assert A.signup_tool(tool_row(9, ts(9, 1), tools="The Ultimate Personality Test", channel="import", **{R.LEAF_FIELD: True})) is None
    assert A.signup_tool(tool_row(10, ts(9, 1), tools="The Ultimate Personality Test", channel="recommendation")) is None
    # nothing on the record
    assert A.signup_tool(tool_row(11, ts(9, 1))) is None


def test_is_paid_by_hand():
    assert A.is_paid(tool_row(1, ts(5, 1), tools="How Rational Are You, Really?", media="cpc,(none)"))
    assert not A.is_paid(tool_row(2, ts(5, 1), tools="Unique Traits Test|How Rational Are You, Really?", media="(none),cpc"))  # came back through an ad
    assert A.is_paid(tool_row(3, ts(3, 20), old=["how rational are you, really?"], medium="cpc"))          # beehiiv's own medium
    assert not A.is_paid(tool_row(4, ts(3, 20), old=["how rational are you, really?"], media="cpc"))       # the media list did not exist yet
    assert A.is_paid(tool_row(5, ts(1, 20), mla="bluedot_impact___biosafety_quiz"))                         # partner-branded page
    assert not A.is_paid(tool_row(6, ts(5, 1), tools="Unique Traits Test", mla="hive___worlds_biggest_problems_quiz"))  # a reader who opted in later
    study_from_ad = tool_row(7, ts(9, 1), tools="Who Attracts You", media="paid_social")
    assert R.bucket(study_from_ad) == R.STUDY and A.is_paid(study_from_ad)                                  # the bucket hides it, the count does not
    assert not A.is_paid(tool_row(8, ts(9, 1), channel="import", **{R.LEAF_FIELD: True}))


def hand_worked_tool_rows():
    return [
        tool_row(1, ts(4, 2), tools="The Ultimate Personality Test"),
        tool_row(2, ts(4, 3), tools="The Ultimate Personality Test|Who Attracts You"),
        tool_row(3, ts(4, 4), tools="the ultimate personality test", status="inactive"),       # left since, still a sign-up
        tool_row(4, ts(5, 1), tools="The Ultimate Personality Test", media="cpc"),             # paid
        tool_row(5, ts(3, 20), old=["ultimate personality test"]),                             # older field, other spelling
        tool_row(6, ts(6, 1), tools="How Rational Are You, Really?", media="cpc", medium="cpc"),
        tool_row(7, ts(6, 2), tools="How Rational Are You, Really?", medium="paid_social"),
        tool_row(8, ts(7, 1), tools="Philosophical Beliefs"),
        tool_row(9, ts(7, 2), tools="Gender Continuum Test"),
        tool_row(10, ts(1, 20), mla="bluedot_impact___artificial_intelligence_quiz"),         # paid, partner-branded
        tool_row(11, ts(2, 10), channel="import"),                                             # uploaded before March 10
        tool_row(12, ts(9, 1), channel="import", **{R.LEAF_FIELD: True}),                      # Leaf batch
        tool_row(13, ts(4, 5), tools="The Ultimate Personality Test", status="invalid"),       # never a subscriber
        tool_row(14, ts(1, 1, 1), channel="import"),                                           # December 2025 upload
    ]


def test_by_tool_by_hand():
    out = A.by_tool(hand_worked_tool_rows(), top=2)
    assert out["tools"] == [
        {"tool": "ultimate personality test", "label": "Ultimate Personality Test", "paid": 1, "organic": 4, "signups": 5},
        {"tool": "how rational are you really", "label": "How Rational Are You, Really?", "paid": 2, "organic": 0, "signups": 2},
    ]
    assert out["others"] == {"tools": 3, "paid": 1, "organic": 2, "signups": 3}
    assert out["no_tool"] == {"by_bucket": {"tools": 1, "leaf": 1}, "paid": 0, "organic": 2, "signups": 2}
    assert out["total"] == {"paid": 4, "organic": 8, "signups": 12}                # 5 + 2 + 3 + 2, rows 13 and 14 left out


def test_by_tool_ties_go_by_name_and_a_short_list_has_no_others():
    third = A.by_tool(hand_worked_tool_rows(), top=3)["tools"][2]
    assert (third["tool"], third["label"], third["paid"]) == ("artificial intelligence quiz", "Artificial Intelligence Quiz", 1)
    everything = A.by_tool(hand_worked_tool_rows(), top=10)
    assert len(everything["tools"]) == 5 and everything["others"] == {"tools": 0, "paid": 0, "organic": 0, "signups": 0}
    assert everything["tools"][3]["label"] == "Gender Continuum Test" and everything["tools"][4]["label"] == "Philosophical Beliefs"
    assert A.by_tool([], top=10)["total"] == {"paid": 0, "organic": 0, "signups": 0}


TOOL_SPELLINGS = {"upt": "The Ultimate Personality Test", "rationality": "How Rational Are You, Really?",
                  "traits": "Unique Traits Test", "beliefs": "Philosophical Beliefs", "values": "Intrinsic Values Test"}


def tool_walk(plan: dict, seed: int = 3) -> list:
    """A walk shaped like the real one, with a planted number of paid and organic sign-ups per tool:
    plan = {tool: (paid, organic)}. Readers also try other tools and come back through ads later,
    some leave, and some addresses fail validation (those are not sign-ups)."""
    rng = random.Random(seed)
    rows = []
    for tool, (paid, organic) in plan.items():
        for i in range(paid + organic):
            is_paid = i < paid
            later = rng.sample(sorted(TOOL_SPELLINGS.values()), rng.randint(0, 2))
            media = ["cpc" if is_paid else "(none)"] + [rng.choice(["(none)", "cpc", "email"]) for _ in later]
            rows.append(tool_row(f"{tool}-{'paid' if is_paid else 'organic'}-{i}", ts(rng.randint(4, 12), rng.randint(1, 28)),
                                 tools="|".join([TOOL_SPELLINGS[tool]] + later), media=",".join(media),
                                 medium="cpc" if is_paid and rng.random() < 0.7 else "",
                                 status=rng.choice(["active", "active", "active", "inactive"])))
        rows += [tool_row(f"{tool}-failed-{i}", ts(6, 1), tools=TOOL_SPELLINGS[tool], media="cpc", status="invalid") for i in range(5)]
    rows += [tool_row(f"leaf-{i}", ts(5, 12), channel="import", **{R.LEAF_FIELD: True}) for i in range(40)]
    rng.shuffle(rows)
    return rows


def test_null_tool_walk_has_no_paid_sign_up():
    """Built with no ad at the sign-up visit (later visits through ads are there to mislead)."""
    plan = {"upt": (0, 900), "rationality": (0, 400), "traits": (0, 250), "beliefs": (0, 120), "values": (0, 60)}
    out = A.by_tool(tool_walk(plan), top=3)
    assert [(r["label"], r["paid"], r["organic"]) for r in out["tools"]] == [
        ("Ultimate Personality Test", 0, 900), ("How Rational Are You, Really?", 0, 400), ("Unique Traits Test", 0, 250)]
    assert out["others"] == {"tools": 2, "paid": 0, "organic": 180, "signups": 180}
    assert out["no_tool"]["organic"] == 40 and out["total"] == {"paid": 0, "organic": 1770, "signups": 1770}


def test_positive_tool_walk_recovers_the_planted_split():
    plan = {"upt": (150, 750), "rationality": (420, 380), "traits": (60, 190), "beliefs": (0, 120), "values": (0, 60)}
    out = A.by_tool(tool_walk(plan, seed=5), top=3)
    assert [(r["label"], r["paid"], r["organic"]) for r in out["tools"]] == [
        ("Ultimate Personality Test", 150, 750), ("How Rational Are You, Really?", 420, 380), ("Unique Traits Test", 60, 190)]
    assert out["others"] == {"tools": 2, "paid": 0, "organic": 180, "signups": 180}
    assert out["total"] == {"paid": 630, "organic": 1540, "signups": 2170}


def test_independent_recount_of_the_tool_walk():
    """The simplest other way: read each planted label back off the row's id, with plain dicts."""
    plan = {"upt": (33, 410), "rationality": (207, 95), "traits": (0, 77), "beliefs": (12, 5), "values": (1, 0)}
    rows = tool_walk(plan, seed=9)
    recount = {}
    for row in rows:
        tool, side = row["id"].split("_")[1].split("-")[:2]
        if tool != "leaf" and side != "failed":
            recount.setdefault(A.tool_key(TOOL_SPELLINGS[tool]), {"paid": 0, "organic": 0})[side] += 1
    out = A.by_tool(rows, top=5)
    assert {r["tool"]: {"paid": r["paid"], "organic": r["organic"]} for r in out["tools"]} == recount
    assert out["total"]["signups"] == sum(sum(v) for v in plan.values()) + 40


def test_the_published_tool_table_adds_up():
    import json
    subscribers = json.loads((SRC / "datapoints.json").read_text())["subscribers"]
    table = subscribers.get("by_tool")
    if table is None:
        pytest.skip("datapoints.json was written before the per-tool table existed")
    parts = table["tools"] + [table["others"], table["no_tool"]]
    for side in ("paid", "organic", "signups"):
        assert sum(r[side] for r in parts) == table["total"][side]
    assert all(r["paid"] + r["organic"] == r["signups"] for r in parts + [table["total"]])
    assert table["total"]["signups"] == subscribers["all"]["signups"]
    assert len(table["tools"]) == 10
    assert [r["signups"] for r in table["tools"]] == sorted((r["signups"] for r in table["tools"]), reverse=True)
    assert sum(table["no_tool"]["by_bucket"].values()) == table["no_tool"]["signups"]


# ---------- the walk's month windows ----------

def test_month_bounds_by_hand():
    spec = importlib.util.spec_from_file_location("year_review_2026_fetch_subscriptions", SRC / "fetch_subscriptions.py")
    walk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(walk)
    utc = lambda *a: int(datetime(*a, tzinfo=timezone.utc).timestamp())  # noqa: E731
    now = utc(2026, 12, 31, 20)
    assert walk.month_bounds(2026, 2, now) == (utc(2026, 2, 1), utc(2026, 3, 1) - 1)        # a whole month, to its last second
    assert walk.month_bounds(2026, 12, now) == (utc(2026, 12, 1), now)                      # the running month stops at now
    assert walk.month_bounds(2026, 12, utc(2027, 3, 1)) == (utc(2026, 12, 1), utc(2027, 1, 1) - 1)   # December rolls into the next year
    assert walk.month_bounds(2026, 6, utc(2026, 5, 20)) is None                             # a month that has not begun


# ---------- the deck builder's pure helpers ----------

def load_deck_lib():
    spec = importlib.util.spec_from_file_location("year_review_2026_deck_lib", SRC / "deck_lib.py")
    lib = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lib)
    return lib


def test_parse_bold_by_hand():
    L = load_deck_lib()
    assert L.parse_bold("a **b** c") == ("a b c", [(2, 3)])
    assert L.parse_bold("**Revenue** reached **$106.7k**.") == ("Revenue reached $106.7k.", [(0, 7), (16, 23)])
    assert L.parse_bold("no marks") == ("no marks", [])
    assert L.parse_bold("") == ("", [])


def test_text_fit_by_hand():
    L = load_deck_lib()
    # 16pt regular: 0.52 x 16 = 8.32pt a glyph, so a 4 in (288pt) column holds 34 characters a line
    assert L.lines_needed("x" * 34, 4, 16) == 1
    assert L.lines_needed("x" * 35, 4, 16) == 2
    assert L.lines_needed("one\ntwo\nthree", 4, 16) == 3
    # two lines of 16pt at 1.2 line height = 38.4pt = 0.533 in; plus one 8pt paragraph gap
    assert L.height_needed("x" * 35, 4, 16) == pytest.approx(38.4 / 72)
    assert L.height_needed("a\nb", 4, 16, space_below_pt=8) == pytest.approx((38.4 + 8) / 72)


def test_chart_geometry_by_hand():
    L = load_deck_lib()
    assert L.bar_lengths([40, 20, 10], 4.0) == [4.0, 2.0, 1.0]
    assert L.bar_lengths([0, 0], 4.0) == [0.0, 0.0] and L.bar_lengths([], 4.0) == []
    with pytest.raises(ValueError):
        L.bar_lengths([1, -1], 4.0)
    # the tallest column (10 + 30 = 40) takes the full 2 in; the other (5 + 5) a quarter of it
    assert L.stack_heights([[10, 30], [5, 5]], 2.0) == [[0.5, 1.5], [0.25, 0.25]]
    assert L.emu(1) == 914400 and L.rgb("#FF8000") == {"red": 1.0, "green": 128 / 255, "blue": 0.0}


def test_deck_requests_and_warnings():
    L = load_deck_lib()
    deck = L.Deck()
    deck.slide("slide_one", notes="say this")
    deck.text("slide_one", "title_one", 0.5, 0.4, 9, 0.5, "A **bold** word", size=28)
    kinds = [next(iter(r)) for r in deck.requests]
    assert kinds[:2] == ["createSlide", "updatePageProperties"] and "createShape" in kinds and "insertText" in kinds
    insert = next(r["insertText"] for r in deck.requests if "insertText" in r)
    assert insert["text"] == "A bold word"                                   # the marks never reach the slide
    spans = [r["updateTextStyle"]["textRange"] for r in deck.requests
             if "updateTextStyle" in r and r["updateTextStyle"]["textRange"]["type"] == "FIXED_RANGE"]
    assert spans == [{"type": "FIXED_RANGE", "startIndex": 2, "endIndex": 6}]
    box = next(r["createShape"] for r in deck.requests if "createShape" in r)["elementProperties"]
    assert box["transform"]["translateX"] == L.emu(0.4) and box["size"]["width"]["magnitude"] == L.emu(9.2)   # one inset wider
    assert deck.warnings == [] and deck.notes == {"slide_one": "say this"}
    deck.text("slide_one", "too_long", 0.5, 2, 2, 0.3, "word " * 40, size=16)   # far too much text for the box
    deck.box("slide_one", "off_page", 9.5, 5.0, 1.0, 1.0, "#000000")
    assert len(deck.warnings) == 2 and "too_long" in deck.warnings[0] and "off_page" in deck.warnings[1]
    with pytest.raises(ValueError):
        deck.text("slide_one", "title_one", 0, 0, 1, 1, "same id again")


def test_bullets_are_styled_after_they_are_created():
    """Slides resets a list's spacing and indents when bullets are created, so the paragraph style
    has to come after createParagraphBullets (seen on the rendered deck, 2026-12-31)."""
    L = load_deck_lib()
    deck = L.Deck()
    deck.slide("slide")
    deck.text("slide", "bullet_list", 1, 1, 4, 2, "one\ntwo", size=16, bullets=True, space_below=8)
    kinds = [next(iter(r)) for r in deck.requests]
    assert kinds.index("createParagraphBullets") < kinds.index("updateParagraphStyle")
    style = next(r["updateParagraphStyle"] for r in deck.requests if "updateParagraphStyle" in r)
    assert style["style"]["spacingMode"] == "NEVER_COLLAPSE" and style["style"]["spaceBelow"]["magnitude"] == 8
    # 16pt: the bullet hangs 0.55 em (8.8pt) left of the first-line indent, the text starts 1.3 em (20.8pt) in
    assert style["style"]["indentFirstLine"]["magnitude"] == pytest.approx(8.8)
    assert style["style"]["indentStart"]["magnitude"] == pytest.approx(20.8)
    assert "indentStart" in style["fields"] and "spacingMode" in style["fields"]
    # a column 4 in wide loses the 1.3 em indent: (288 - 20.8) / 8.32 = 32 characters a line
    assert L.lines_needed("x" * 32, 4, 16, indent_in=L.bullet_indent(16)) == 1
    assert L.lines_needed("x" * 33, 4, 16, indent_in=L.bullet_indent(16)) == 2
    plain = L.Deck()
    plain.slide("slide")
    plain.text("slide", "paragraph", 1, 1, 4, 2, "one", size=16)
    assert "createParagraphBullets" not in [next(iter(r)) for r in plain.requests]
    assert "indentStart" not in next(r["updateParagraphStyle"] for r in plain.requests if "updateParagraphStyle" in r)["fields"]


def test_table_highlight_and_line_chart_labels():
    L = load_deck_lib()
    deck = L.Deck()
    deck.slide("slide")
    deck.table("slide", "table", 0.5, 1, [3, 2, 2], [["a", "b", "c"], ["d", "1", "2"], ["e", "3", "4"]], highlight_rows=(2,))
    inner = [r["updateTableBorderProperties"] for r in deck.requests
             if "updateTableBorderProperties" in r and r["updateTableBorderProperties"]["borderPosition"] == "INNER_VERTICAL"]
    assert len(inner) == 1 and inner[0]["tableRange"]["location"]["rowIndex"] == 2      # no white rules across the tint
    assert inner[0]["tableBorderProperties"]["tableBorderFill"]["solidFill"]["color"]["rgbColor"] == L.rgb("#EAF3FE")
    # three points 1 in apart from x = 2: the label of the first sits to its LEFT and ends 0.1 in before the point
    deck.line_chart("slide", "chart", 2, 1, 2, 3, [1, 2, 4], {0: ("$1k", "left"), 2: ("$4k", "right")})
    shapes = {r["createShape"]["objectId"]: r["createShape"]["elementProperties"] for r in deck.requests if "createShape" in r}
    left = shapes["chart_lab0"]
    right_edge = left["transform"]["translateX"] + left["size"]["width"]["magnitude"]
    assert right_edge == pytest.approx(L.emu(2 - 0.1 + L.INSET), abs=2)
    assert shapes["chart_lab2"]["transform"]["translateX"] == pytest.approx(L.emu(4 + 0.1 - L.INSET), abs=2)
    assert deck.warnings == []


def test_opens_window_by_hand():
    """The goal function counts back window_days - 1 days from the `today` it is given and drops its
    last fresh_days, so these arguments must make it cover Nov 1 to Dec 31 and nothing else."""
    from datetime import date, timedelta
    def covered(kw):      # (oldest, newest) edition dates the goal function would keep
        return kw["today"] - timedelta(days=kw["window_days"] - 1), kw["today"] - timedelta(days=kw["fresh_days"])

    # the deck's own window is November (Igor, 2027-01-01: "use the average of November")
    assert (A.OPENS_FROM, A.OPENS_TO) == (date(2026, 11, 1), date(2026, 11, 30))
    november = A.opens_window(A.OPENS_FROM, A.OPENS_TO, date(2027, 1, 1))
    # 30 days, counted back from Dec 1 = 31; every November edition is a month old, so only Dec 1 is dropped
    assert november == {"today": date(2026, 12, 1), "window_days": 31, "fresh_days": 1}
    assert covered(november) == (date(2026, 11, 1), date(2026, 11, 30))
    # December, the window of his second instruction: read on Jan 1 the editions of Dec 30 and 31 are too fresh
    december = A.opens_window(date(2026, 12, 1), date(2026, 12, 31), date(2027, 1, 1))
    assert december == {"today": date(2027, 1, 1), "window_days": 32, "fresh_days": 3}
    first, last = date(2026, 11, 1), date(2026, 12, 31)

    # read on Jan 1: November has 30 days and December 31, so 61 days, counted back from Jan 1 = 62;
    # editions of Dec 30 and 31 are under 3 days old and stay out
    on_jan_1 = A.opens_window(first, last, date(2027, 1, 1))
    assert on_jan_1 == {"today": date(2027, 1, 1), "window_days": 62, "fresh_days": 3}
    assert covered(on_jan_1) == (date(2026, 11, 1), date(2026, 12, 29))
    # read on Jan 10: every December edition is old enough, and no January edition gets in
    assert covered(A.opens_window(first, last, date(2027, 1, 10))) == (first, last)
    # read on Dec 20, before the window has ended: nothing newer than Dec 17
    assert covered(A.opens_window(first, last, date(2026, 12, 20))) == (first, date(2026, 12, 17))
    assert covered(december) == (date(2026, 12, 1), date(2026, 12, 29))


# ---------- added 2027-01-01: what moved MRR, the three costs, revenue by month ----------

def plan(tier, monthly, created, ended=None, status=None):
    names = {"Navigator": "Clearer Thinking Plus - Navigator", "Explorer": "Clearer Thinking Plus - Explorer",
             "Supporter": "Clearer Thinking Plus - Supporter", "old": "Clearer Thinking Supporter"}
    return {"products": [names[tier]], "monthly": monthly, "created": created, "ended_at": ended,
            "status": status or ("canceled" if ended else "active"), "reason": "cancellation_requested" if ended else None}


def test_mrr_bridge_and_tier_flow_by_hand():
    plans = [
        plan("Navigator", 99, "2026-10-10"),                                   # stays
        plan("Navigator", 99, "2026-10-20", "2026-11-30"),                     # counts on its last day, gone after
        plan("Explorer", 29, "2026-09-01", "2026-12-10"),
        plan("Navigator", 99, "2026-12-05"),                                   # new
        plan("Supporter", 9, "2026-12-02", "2026-12-20"),                      # came and went in between: moves nothing
        plan("Navigator", 99, "2026-11-01", status="incomplete_expired"),      # never paid
        plan("old", 5, "2024-06-01"),
    ]
    assert A.plan_tier(plans[0]) == "Navigator" and A.plan_tier(plans[4]) == "Supporter"
    assert A.plan_tier(plans[6]) == "Earlier Supporter plan"
    assert A.mrr_on(plans, "2026-11-30") == 99 + 99 + 29 + 5 == 232
    assert A.mrr_on(plans, "2026-12-31") == 99 + 99 + 5 == 203
    bridge = A.mrr_bridge(plans, "2026-11-30", "2026-12-31")
    assert (bridge["mrr_start"], bridge["mrr_end"]) == (232, 203)
    assert bridge["lost"]["plans"] == 2 and bridge["lost"]["monthly"] == 128
    assert bridge["lost"]["by_tier"] == {"Navigator": {"plans": 1, "monthly": 99}, "Explorer": {"plans": 1, "monthly": 29}}
    assert bridge["won"] == {"plans": 1, "monthly": 99, "by_tier": {"Navigator": {"plans": 1, "monthly": 99}}}
    assert bridge["mrr_start"] - bridge["lost"]["monthly"] + bridge["won"]["monthly"] == bridge["mrr_end"]
    assert bridge["lost"]["days_as_member"] == {"Navigator": [41], "Explorer": [100]}   # Oct 20 to Nov 30, Sep 1 to Dec 10
    assert bridge["lost"]["reasons"] == {"cancellation_requested": 2}
    flow = A.tier_flow(plans, "Navigator", ["2026-10-31", "2026-11-30", "2026-12-31"])
    assert [(r["start"], r["joined"], r["left"], r["end"]) for r in flow] == [(2, 0, 0, 2), (2, 1, 1, 2)]
    # a team test plan, cancelled the day it started, is nobody joining or leaving
    assert A.tier_flow(plans + [plan("Navigator", 99, "2026-12-08", "2026-12-08")], "Navigator", ["2026-11-30", "2026-12-31"])[0]["joined"] == 1


def steady_navigators(months_with_joins):
    """Five Navigators join on the 1st of each month from July on and each stays through the last day
    of the month after (two monthly payments), so five leave every month from September on."""
    out = []
    for m in months_with_joins:
        end_month = m + 1
        last_day = {8: 31, 9: 30, 10: 31, 11: 30, 12: 31}[end_month]
        out += [plan("Navigator", 99, f"2026-{m:02d}-01", f"2026-{end_month:02d}-{last_day}") for _ in range(5)]
    return out


def test_mrr_change_null_and_positive():
    days = ["2026-09-30", "2026-10-31", "2026-11-30", "2026-12-31"]
    # null: joins keep coming, so leaving at the same pace moves nothing
    flow = A.tier_flow(steady_navigators([7, 8, 9, 10, 11]), "Navigator", days)
    assert [(r["joined"], r["left"], r["end"]) for r in flow] == [(5, 5, 10), (5, 5, 10), (0, 5, 5)]      # no December cohort yet
    december = [plan("Navigator", 99, "2026-12-01") for _ in range(5)]
    steady = steady_navigators([7, 8, 9, 10, 11]) + december
    assert [(r["joined"], r["left"], r["end"]) for r in A.tier_flow(steady, "Navigator", days)] == [(5, 5, 10)] * 3
    bridge = A.mrr_bridge(steady, "2026-11-30", "2026-12-31")
    assert bridge["mrr_start"] == bridge["mrr_end"] == 990 and bridge["lost"]["monthly"] == bridge["won"]["monthly"] == 495
    # positive: the same people leave, nobody joins in December, and MRR falls by exactly the leavers
    stopped = A.mrr_bridge(steady_navigators([7, 8, 9, 10, 11]), "2026-11-30", "2026-12-31")
    assert (stopped["mrr_start"], stopped["mrr_end"]) == (990, 495)
    assert stopped["lost"]["plans"] == 5 and stopped["won"]["plans"] == 0


def test_coaching_cost_by_hand():
    # Feb 1 to Jul 2 is 152 days = 5 months of 30.4 days; two Navigators make 10 Navigator-months
    two = [plan("Navigator", 99, "2025-12-01"), plan("Navigator", 99, "2026-01-01")]
    assert A.tier_months(two, "Navigator", "2026-02-01", "2026-07-02") == pytest.approx(10.0)
    assert A.tier_months(two, "Explorer", "2026-02-01", "2026-07-02") == 0
    ledger = {"rate_usd": 10, "navigator_sessions": [{"from": "2026-02-01", "to": "2026-07-02", "sessions": 20}],
              "trial_sessions": [{"sessions": 4}], "estimate_from": "2026-07-03", "estimate_to": "2026-12-01"}   # also 152 days
    cost = A.coaching_cost(ledger, two)
    assert cost["sessions_per_navigator_month"] == 2.0 and cost["estimated_sessions"] == 20
    assert (cost["reported_usd"], cost["estimated_usd"], cost["total_usd"]) == (240, 200, 440)       # (20 + 4) x 10, 20 x 10
    # one of the two leaves on Sep 16: 76 of the 152 days, so 7.5 Navigator-months and 15 sessions
    one_leaves = [two[0], plan("Navigator", 99, "2026-01-01", "2026-09-16")]
    cost = A.coaching_cost(ledger, one_leaves)
    assert cost["unreported_navigator_months"] == 7.5 and cost["estimated_usd"] == 150 and cost["total_usd"] == 390
    # two reported periods with different paces give the range of the estimate
    split = {**ledger, "navigator_sessions": [{"from": "2026-02-01", "to": "2026-04-17", "sessions": 5},      # 76 days, 5 months, pace 1
                                              {"from": "2026-04-18", "to": "2026-07-02", "sessions": 15}]}     # 76 days, 5 months, pace 3
    cost = A.coaching_cost(split, two)
    assert (cost["estimate_low_usd"], cost["estimated_usd"], cost["estimate_high_usd"]) == (100, 200, 300)


def perk_row(finished=None, subscriptions=(), costs=(), shipment="N/A"):
    return {"finished": finished, "subscriptions": list(subscriptions), "costs": list(costs), "shipment_cost": shipment}


def test_perks_cost_by_hand():
    rows = [
        perk_row(finished="2024-06-11", costs=[20.0, 8.0]),                                  # 2024
        perk_row(subscriptions=["2025-09-01"], costs=[30.0]),                                # 2025
        perk_row(costs=[27.0, "N/A"]),                                                       # no date, between Sep 2025 and Feb 2026
        perk_row(subscriptions=["2024-07-01", "2026-02-10"], costs=[28.0], shipment=5.0),    # came back in 2026
        perk_row(subscriptions=["2025-12-29"], costs=[26.0], shipment=6.0),                  # subscribed earlier, asked in 2026
        perk_row(subscriptions=["2026-05-01"], costs=["N/A"], shipment=17.5),
        perk_row(costs=[25.0]),                                                              # last row, nothing below it
    ]
    assert A.perk_bounds(rows) == [("2024-06-11", "2024-06-11"), ("2025-09-01", "2025-09-01"), ("2025-09-01", "2026-02-10"),
                                   ("2026-02-10", "2026-02-10"), ("2026-02-10", "2026-05-01"), ("2026-05-01", "2026-05-01"),
                                   ("2026-05-01", None)]
    cost = A.perks_cost(rows, 2026)
    assert cost["inside"] == {"requests": 4, "perks": 79.0, "shipping": 28.5, "total": 107.5}     # 28 + 26 + 25; 5 + 6 + 17.5
    assert cost["maybe"] == {"requests": 1, "perks": 27.0, "shipping": 0.0, "total": 27.0}
    assert A.perks_cost(rows, 2025)["inside"] == {"requests": 1, "perks": 30.0, "shipping": 0.0, "total": 30.0}
    assert A.perks_cost(rows, 2025)["maybe"]["requests"] == 1 and A.perks_cost(rows, 2024)["inside"]["total"] == 28.0
    # a sheet with a date on every row leaves nothing in doubt
    dated = [perk_row(finished="2025-12-30", costs=[10.0]), perk_row(finished="2026-01-02", costs=[12.0], shipment=3.0)]
    assert A.perks_cost(dated, 2026) == {"inside": {"requests": 1, "perks": 12.0, "shipping": 3.0, "total": 15.0},
                                         "maybe": {"requests": 0, "perks": 0.0, "shipping": 0.0, "total": 0.0}}


def test_revenue_by_month_by_hand():
    stripe_monthly = {"2026-11": {"subscriptions": 100.0, "pdf": 20.0, "other": 5.0}, "2026-12": {"subscriptions": 110.0, "pdf": 0.0}}
    dated = {"Content sponsorships": [["2026-11", 50.0, "a flat fee"]], "Affiliates": [["2026-12", 30.0, ""]]}
    # a deal whose weeks add up to 100 and whose cap holds it to 90: each week is scaled by 0.9; January stays in December
    deals = [{"amount": 90.0, "weeks": [{"label": "Nov 14", "amount": 60.0}, {"label": "Dec 8", "amount": 30.0},
                                        {"label": "Jan 7 (podcast only)", "amount": 10.0}]}]
    rows = A.revenue_by_month(stripe_monthly, dated, deals, {"Content sponsorships": 140.0, "Affiliates": 30.0})
    assert rows == [
        {"month": "2026-11", "memberships": 100.0, "other_stripe": 25.0, "sponsorships": 104.0, "other": 0.0, "total": 229.0},
        {"month": "2026-12", "memberships": 110.0, "other_stripe": 0.0, "sponsorships": 36.0, "other": 30.0, "total": 176.0}]
    assert sum(r["total"] for r in rows) == 100 + 25 + 110 + 140 + 30
    assert A.week_month("Nov 14") == "2026-11" and A.week_month("Jan 14 (podcast only)") == "2026-12"
    with pytest.raises(ValueError, match="Affiliates"):                                  # a line that does not add up is an error
        A.revenue_by_month(stripe_monthly, dated, deals, {"Content sponsorships": 140.0, "Affiliates": 31.0})


def test_no_google_file_id_in_the_public_sources():
    """This repo is public: ids of Google files belong in the ignored data/ folder."""
    import re
    for path in sorted(SRC.glob("*.py")) + sorted(SRC.glob("*.json")) + [Path(__file__)]:
        found = re.findall(r"(?<![A-Za-z0-9_-])1[A-Za-z0-9_-]{43}(?![A-Za-z0-9_-])", path.read_text())
        assert not found, f"{path.name} holds what looks like a Google file id"


# ---- updating a deck that was edited by hand: only the named slides, each where it stands ----

def _slide_requests(*slide_ids):
    """What a Deck would hold for slides with one text box each."""
    out = []
    for sid in slide_ids:
        out.append({"createSlide": {"objectId": sid, "slideLayoutReference": {"predefinedLayout": "BLANK"}}})
        out.append({"createShape": {"objectId": f"{sid}_box", "elementProperties": {"pageObjectId": sid}}})
        out.append({"insertText": {"objectId": f"{sid}_box", "text": sid.upper()}})
    return out


def test_requests_by_slide_by_hand():
    L = load_deck_lib()
    parts = L.requests_by_slide(_slide_requests("a", "b"))
    assert list(parts) == ["a", "b"]
    assert [list(r)[0] for r in parts["a"]] == ["createSlide", "createShape", "insertText"]
    assert parts["b"][2]["insertText"]["text"] == "B"
    assert L.requests_by_slide([]) == {}
    with pytest.raises(ValueError):
        L.requests_by_slide([{"insertText": {"objectId": "x", "text": "no slide yet"}}])


def _apply(order, deletes, creates):
    """What the deck's slide order becomes: the Slides API removes, then inserts at insertionIndex."""
    order = [sid for sid in order if sid not in {d["deleteObject"]["objectId"] for d in deletes}]
    for request in creates:
        if "createSlide" in request:
            order.insert(request["createSlide"]["insertionIndex"], request["createSlide"]["objectId"])
    return order


def test_replace_in_place_by_hand():
    L = load_deck_lib()
    requests = _slide_requests("a", "b", "c", "d")      # the builder's order
    live = ["a", "c", "d", "b"]                           # someone moved b to the end
    deletes, creates = L.replace_in_place(live, requests, ["b", "c"])
    assert deletes == [{"deleteObject": {"objectId": "c"}}, {"deleteObject": {"objectId": "b"}}]
    made = [r["createSlide"] for r in creates if "createSlide" in r]
    assert [(m["objectId"], m["insertionIndex"]) for m in made] == [("c", 1), ("b", 3)]
    assert len(creates) == 6 and creates[2]["insertText"]["text"] == "C"
    assert _apply(live, deletes, creates) == live        # the hand-set order survives
    # the builder's own requests are not changed by it
    assert "insertionIndex" not in requests[3]["createSlide"]
    # a slide named twice is replaced once
    assert L.replace_in_place(live, requests, ["d", "d"])[0] == [{"deleteObject": {"objectId": "d"}}]


@pytest.mark.parametrize("seed", range(8))
def test_replace_in_place_keeps_any_order(seed):
    L = load_deck_lib()
    rng = random.Random(seed)
    ids = [f"s{i}" for i in range(9)]
    live = ids[:]
    rng.shuffle(live)
    chosen = rng.sample(ids, rng.randint(1, 8))
    deletes, creates = L.replace_in_place(live, _slide_requests(*ids), chosen)
    assert _apply(live, deletes, creates) == live
    assert {d["deleteObject"]["objectId"] for d in deletes} == set(chosen)


def test_replace_in_place_refuses_what_it_cannot_do():
    L = load_deck_lib()
    requests = _slide_requests("a", "b")
    with pytest.raises(ValueError):
        L.replace_in_place(["a", "b"], requests, ["z"])            # not a slide of the builder
    with pytest.raises(ValueError):
        L.replace_in_place(["a", "x"], requests, ["b"])            # not in the live deck
    with pytest.raises(ValueError):
        L.replace_in_place(["a", "b"], requests, ["a", "b"])       # a deck cannot be left empty
    with pytest.raises(ValueError):
        L.replace_in_place(["a", "b"], requests, [])
