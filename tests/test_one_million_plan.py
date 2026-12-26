"""Tests for reports/one_million_plan_2026-12-26_src: the list model (hand-worked cases, a null and a positive
scenario, an independent day-by-day recount) and the page built from it."""
import copy
import importlib.util
import json
import math
import re
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "reports" / "one_million_plan_2026-12-26_src"
spec = importlib.util.spec_from_file_location("one_million_build", SRC / "build.py")
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)
M = b.M
from md_report import recommendations  # noqa: E402  (build.py put reports/ on sys.path)

NEVER = {"day_one": 0.0, "steps": [(10 ** 6, 0.0)]}                 # nobody ever leaves
STEP = {"day_one": 0.1, "steps": [(30, 0.2), (10 ** 6, 0.0)]}       # 10% at once, 20% a month for a month, then none
HALF = {"day_one": 0.5, "steps": [(10 ** 6, 0.0)]}                  # half leave at once, the rest stay
PLAIN = {"organic": 1.0, "study": 1.0, "ads": 1.0, "batches": 1.0}


# ---------- the leaving curve ----------

def test_survival_by_hand():
    assert M.survival(STEP, 0) == 1.0
    assert M.survival(STEP, 15) == pytest.approx(0.9 * math.exp(-0.1))
    assert M.survival(STEP, 30) == pytest.approx(0.9 * math.exp(-0.2))
    assert M.survival(STEP, 300) == pytest.approx(0.9 * math.exp(-0.2))        # nothing leaves after the first month
    assert M.survival(STEP, 30, scale=0.5) == pytest.approx(0.95 * math.exp(-0.1))
    assert M.survival(STEP, 30, scale=0) == 1.0


def test_month_yield_averages_the_tenures_of_the_cohort():
    assert M.month_yield(NEVER, 0) == 1.0
    assert M.month_yield(HALF, 3) == 0.5
    # joining month: tenures 0.5 .. 29.5 days, so the mean of 0.9 * exp(-0.2 * t / 30)
    by_hand = sum(0.9 * math.exp(-0.2 * (d + 0.5) / 30) for d in range(30)) / 30
    assert M.month_yield(STEP, 0) == pytest.approx(by_hand)
    assert M.month_yield(STEP, 2) == pytest.approx(0.9 * math.exp(-0.2))


def test_measured_curve_and_scales_read_the_diagnosis(tmp_path):
    cells = [{"group": "organic", "tenure": name, "rate_30d": 12.0 - 2 * i} for i, (name, _) in enumerate(M.TENURE_ENDS)]
    data = {"window": {"cells": cells + [{"group": "study", "tenure": "under 2 weeks", "rate_30d": 99}]},
            "early_exit_shares_mature": {"organic": {"before_any_email": 0.05}},
            "reader_yield_by_group": [{"key": "organic", "per_100": {"active": 80}}, {"key": "ads", "per_100": {"active": 90}},
                                      {"key": "study", "per_100": {"active": 70}}]}
    path = tmp_path / "datapoints.json"
    path.write_text(json.dumps(data))
    curve = M.measured_curve(path=path)
    assert curve == {"day_one": 0.05, "steps": [(14, 0.12), (30, 0.10), (60, 0.08), (120, 0.06), (240, 0.04), (10 ** 6, 0.02)]}
    assert M.leave_scales(path) == pytest.approx({"organic": 1.0, "ads": 0.5, "study": 1.5})   # 10, 20 and 30 of 100 gone


def test_the_real_curve_matches_the_diagnosis_figures():
    curve, scales = M.measured_curve(), M.leave_scales()
    assert curve["day_one"] == pytest.approx(0.052, abs=0.001)
    assert [round(100 * rate, 1) for _, rate in curve["steps"]] == [10.2, 5.7, 3.9, 2.6, 1.9, 1.0]
    assert scales["ads"] < scales["study"] < scales["batches"] < scales["organic"] == 1.0


# ---------- inflow shapes ----------

def test_ramp_keeps_the_total_and_climbs():
    assert M.ramp(1200, 1) == [100.0] * 12
    assert M.ramp(300, 11) == [0.0] * 10 + [150.0, 150.0]
    assert M.ramp(300, 11, 2) == pytest.approx([0.0] * 10 + [100.0, 200.0])     # weights 0.5 and 1
    flow = M.ramp(9000, 4, 6)
    assert sum(flow) == pytest.approx(9000) and flow[:3] == [0.0, 0.0, 0.0]
    assert flow[3] < flow[4] < flow[8] == flow[11]
    assert M.ramp(0, 3) == [0.0] * 12 and M.ramp(500, 13) == [0.0] * 12


def test_events_decay_and_base_rates():
    assert M.events({"2": 5, "11": 7, "2 ": 1}) == [0.0, 6.0] + [0.0] * 8 + [7.0, 0.0]
    assert M.decaying(100, 0.5)[:3] == [100, 50, 25]
    assert M.base_rates(0.02, 0.01, 3) == pytest.approx([0.02, 0.015] + [0.01] * 10)


def test_avoided_exits_ramp_in():
    inp = {"retention": {"start_month": 3, "ramp_months": 2, "mid": 1000}}
    assert M.avoided_exits(inp, "mid") == [0.0, 0.0, 500.0] + [1000.0] * 9


# ---------- the projection ----------

def test_no_one_leaves_means_start_plus_inflow():
    path = M.project(1000, [0.0] * 12, [([100.0] * 12, 1.0)], NEVER)
    assert path == pytest.approx([1000 + 100 * (k + 1) for k in range(12)])


def test_constant_rate_without_inflow_is_a_power():
    path = M.project(1000, [0.1] * 12, [], NEVER)
    assert path == pytest.approx([1000 * 0.9 ** (k + 1) for k in range(12)])


def test_a_cohort_follows_its_curve_and_its_scale():
    flow = M.events({"3": 100})
    assert M.project(0, [0.0] * 12, [(flow, 1.0)], HALF) == pytest.approx([0, 0] + [50.0] * 10)
    assert M.project(0, [0.0] * 12, [(flow, 0.5)], HALF) == pytest.approx([0, 0] + [75.0] * 10)   # half the losses
    assert M.project(500, [0.0] * 12, [], NEVER, avoided=[10.0] * 12)[-1] == pytest.approx(620)     # saved exits stay


# ---------- paid acquisition ----------

def test_price_curve_by_hand():
    # 100 subscribers at $1; the price doubles when the volume doubles (exponent 1)
    assert M.paid_cost(50, 100, 1.0, 1) == 1.0                      # never cheaper than the anchor
    assert M.paid_cost(400, 100, 1.0, 1) == pytest.approx(4.0)
    assert M.paid_budget(400, 100, 1.0, 1) == pytest.approx(1600)
    assert M.paid_subscribers(1600, 100, 1.0, 1) == pytest.approx(400)
    assert M.paid_subscribers(50, 100, 1.0, 1) == pytest.approx(50)       # under the anchor budget: flat price
    assert M.paid_subscribers(900, 100, 3.0, 0) == pytest.approx(300)     # exponent 0 = one price at any volume


@pytest.mark.parametrize("exponent", [0.05, 0.2, 0.3])
def test_budget_and_subscribers_are_inverses(exponent):
    for subs in (3_000, 7_000, 68_000, 269_000):
        budget = M.paid_budget(subs, 7000, 2.8, exponent)
        assert M.paid_subscribers(budget, 7000, 2.8, exponent) == pytest.approx(subs)


# ---------- scenarios on a small made-up list ----------

def toy_inputs():
    return {"target": 2000,
            "baseline": {"start_list": 1000, "tools_per_month": 10, "other_per_month": 0, "ads_per_month": 0,
                         "study_tail_first_month": 0, "study_tail_monthly_factor": 1.0,
                         "base_rate_start": 0.0, "base_rate_settled": 0.0, "base_rate_settle_month": 7},
            "retention": {"start_month": 1, "ramp_months": 1, "low": 0, "mid": 0, "high": 0},
            "levers": {"a": {"shape": "ramp", "start_month": 1, "low": 0, "mid": 0, "high": 1200}},
            "paid": {"start_month": 1, "ramp_months": 1, "leaves_like": "ads"},
            "filler": {"start_month": 1, "ramp_months": 1, "leave_scale": 1.0}}


def test_baseline_by_hand_and_the_null_scenario():
    inp = toy_inputs()
    base = M.scenario(inp, NEVER, PLAIN)
    assert base["end"] == pytest.approx(1120)                      # 1,000 + 12 x 10, nobody leaves
    assert base["exits"] == pytest.approx([0.0] * 12)
    null = M.scenario(inp, NEVER, PLAIN, "mid")                    # every lever at zero: nothing may change
    assert null["path"] == pytest.approx(base["path"]) and null["gross"] == {"a": 0}


def test_a_lever_of_known_size_adds_exactly_that():
    inp = toy_inputs()
    high = M.scenario(inp, NEVER, PLAIN, "high")
    assert high["end"] == pytest.approx(1120 + 1200)
    with_half = M.scenario(inp, HALF, PLAIN, "high")               # half of every sign-up leaves at once
    assert with_half["end"] == pytest.approx(1000 + 60 + 600)
    assert with_half["exits"] == pytest.approx([55.0] * 12)        # half of 10 + 100 a month


def test_paid_needed_lands_on_the_target():
    inp = toy_inputs()
    need = M.paid_needed(inp, HALF, PLAIN, "mid", 2000)
    assert need["short"] == pytest.approx(2000 - 1060) and need["quality"] == pytest.approx(2 * 940)
    assert M.scenario(inp, HALF, PLAIN, "mid", paid_subs=need["quality"])["end"] == pytest.approx(2000)
    assert M.scenario(inp, HALF, PLAIN, "mid", filler_subs=need["worldwide"])["end"] == pytest.approx(2000)
    assert M.paid_needed(inp, NEVER, PLAIN, "high", 2000)["quality"] == 0      # already past the target


# ---------- the real plan ----------

@pytest.fixture(scope="module")
def real():
    inp, curve, scales = M.load()
    return inp, curve, scales, b.runs(inp, curve, scales)


def day_by_day_end(inp, curve, scales):
    """The baseline's Dec 31 list, recounted one day at a time: each day's sign-ups are followed along the
    survival curve to day 360, and today's list loses a daily share of that month's rate."""
    base = inp["baseline"]
    rates = M.base_rates(base["base_rate_start"], base["base_rate_settled"], base["base_rate_settle_month"])
    steady = (base["tools_per_month"] + base["other_per_month"] + base["ads_per_month"]) / 30
    old, new = base["start_list"], 0.0
    for day in range(360):
        month = day // 30
        old *= (1 - rates[month]) ** (1 / 30)
        tail = base["study_tail_first_month"] * base["study_tail_monthly_factor"] ** month / 30
        left = 360 - day - 0.5
        new += steady * M.survival(curve, left) + tail * M.survival(curve, left, scales["study"])
    return old + new


def test_baseline_agrees_with_a_day_by_day_recount(real):
    inp, curve, scales, r = real
    assert r["base"]["end"] == pytest.approx(day_by_day_end(inp, curve, scales), rel=0.005)


def test_baseline_reproduces_the_measured_exits(real):
    exits = real[3]["base"]["exits"]
    assert exits[0] == pytest.approx(13_245, rel=0.02)      # Nov 1 to Dec 26 average per 30 days
    assert exits[6] == pytest.approx(9_900, rel=0.03)       # settled middle of the Nov 27 diagnosis


def test_the_runs_hang_together(real):
    inp, curve, scales, r = real
    ends = [r["base"]["end"]] + [r["cases"][c]["end"] for c in M.CASES]
    assert ends == sorted(ends) and ends[0] < inp["baseline"]["start_list"]
    assert r["on_track"]["end"] == pytest.approx(inp["target"])
    tier_ends = [t["ends"]["mid"] for t in r["tiers"]]
    assert tier_ends == sorted(tier_ends) and tier_ends[0] > r["cases"]["mid"]["end"]
    shown = next(t for t in r["tiers"] if t["budget"] == inp["paid"]["shown_tier"])
    assert shown["ends"]["mid"] == pytest.approx(r["shown"]["end"])
    assert r["quality_budgets"]["low"] < r["quality_budgets"]["mid"] < r["quality_budgets"]["high"]
    for case in M.CASES:                                     # a lever never shrinks from low to high
        assert all(r["cases"]["low"]["gross"][k] <= r["cases"]["mid"]["gross"][k] <= r["cases"]["high"]["gross"][k]
                   for k in inp["levers"])


def test_figures_are_the_runs_formatted(real):
    inp, curve, scales, r = real
    f = b.figures(inp, curve, scales, r)
    assert f["start"] == "658,939" and f["target"] == "1,000,000" and f["gap_from_today"] == "341,000"
    assert f["baseline_end"] == b.near(r["base"]["end"], 1000)
    assert f["mid_short"] == b.near(inp["target"] - r["cases"]["mid"]["end"], 1000)
    assert f["after_cleanup"] == "549,000" and f["gap_after_cleanup"] == "451,000"
    assert f["cents_per_sub"] == "18" and f["workspace_room"] == "24,000"
    assert b.money(148_000) == "$150,000" and b.money(1_561_616) == "$1.6 million" and b.money(15_000) == "$15,000"
    assert b.near(766_736, 1000) == "767,000" and b.price(4.412) == "$4.41"


def test_figures_follow_the_inputs(real):
    inp, curve, scales, _ = real
    bigger = copy.deepcopy(inp)
    bigger["baseline"]["start_list"] += 100_000
    f, g = b.figures(inp, curve, scales), b.figures(bigger, curve, scales)
    assert g["start"] == "758,939" and g["gap_from_today"] == "241,000"
    assert int(g["baseline_end"].replace(",", "")) > int(f["baseline_end"].replace(",", ""))


# ---------- the page ----------

def test_fill_rejects_an_unknown_key():
    assert b.fill("a {{x}} b", {"x": "1"}) == "a 1 b"
    with pytest.raises(KeyError):
        b.fill("{{missing}}", {})


def test_the_plan_text_is_filled_scored_and_clean(real):
    inp, curve, scales, _ = real
    md = b.SRC.read_text()
    assert "\u2014" not in md and "\u2013" not in md                  # no em or en dashes (Igor's rule)
    recs = recommendations(md)
    scores = [score for _, _, score in recs]
    assert len(recs) >= 5 and [number for number, _, _ in recs] == list(range(1, len(recs) + 1))
    assert scores == sorted(scores, reverse=True)                     # best first
    for block in re.split(r"^### \d+\. ", md, flags=re.M)[1:]:
        assert "**The case for.**" in block and "**The case against.**" in block
    values = b.figures(inp, curve, scales)
    used = set(b.PLACEHOLDER.findall(md))
    assert used - set(values) == {"chart_paths", "chart_bridge"}      # every other key is a computed figure
    html = b.build(md, inp, curve, scales)
    assert "{{" not in html and "\u2014" not in html
    assert html.count("<svg") == 1 and html.count('class="seg-row"') == 3 and 'id="tip"' in html
    assert re.search(r"<h1[^>]*>.*</h1>\s*<p>\d{4}-\d{2}-\d{2} \d{2}:\d{2}(am|pm) · ", html)
    assert html.count('<span class="score') == 2 * len(recs)          # one badge in the table, one on the heading
