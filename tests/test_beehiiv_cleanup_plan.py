"""Tests for reports/beehiiv_cleanup_2026-12-11_src/build.py: the figures worked out from segments.json, the
placeholder filling, and the format of the real plan."""
import copy
import importlib.util
import json
import re
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "reports" / "beehiiv_cleanup_2026-12-11_src"
spec = importlib.util.spec_from_file_location("cleanup_build", SRC / "build.py")
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)
from md_report import recommendations  # noqa: E402  (build.py put reports/ on sys.path)

# A list of 100,000 with round numbers, small enough to work every figure out by hand.
ROUND = {
    "P0": {"n": 100_000},
    "kept": {"A": {"probe": "P1"}, "B": {"probe": "B"}, "C": {"probe": "C"},
             "D": {"probe": "S2"}, "E": {"probe": "B2"}, "F": {"probe": "W2"}},
    "P1": {"n": 3_000, "lifetime_open_rate": 25.2}, "B": {"n": 10_000}, "C": {"n": 10_000},
    "S2": {"n": 1_000}, "B2": {"n": 3_000}, "W2": {"n": 2_000},
    "P12": {"n": 1_000},                                   # in A and never opened
    "Q4": {"n": 70_000},                                   # ever opened or clicked
    "P14": {"n": 45_000}, "P5": {"n": 25_000},             # silent 90+ and 180+ days
    "P10": {"n": 12_500}, "P3": {"n": 12_000}, "C_all": {"n": 10_100},
    "P11": {"n": 14_000}, "P6": {"n": 11_000}, "P15": {"n": 10_750}, "K1": {"n": 5_000},
    "Q1": {"n": 100}, "Q2": {"n": 800}, "Q3": {"n": 200},
    "kept_metrics": {"A": {"delivered": 60_000}, "B": {"delivered": 400_000},
                     "C": {"delivered": 500_000, "lifetime_open_rate": 6.2},
                     "D": {"delivered": 30_000}, "E": {"delivered": 90_000}, "F": {"delivered": 30_000}},
    "workspace": {"max_subscriptions": 120_000, "max_subscriptions_on_2026_11_06": 110_000,
                  "other_publications_active": {"Dating App": 15_000, "Another": 1_000}},
    "stripe": {"buyer_addresses": 200, "found_in_beehiiv": 180, "active_in_beehiiv": 150,
               "current_paying_subscribers": 20, "current_paying_active_engaged": 15,
               "current_paying_active_never_opened_newer": 2, "current_paying_beehiiv_inactive": 2,
               "current_paying_beehiiv_invalid": 1,
               "buyers_in_A": 2, "buyers_in_B": 3, "buyers_in_C": 5, "buyers_in_D": 2, "buyers_in_E": 4, "buyers_in_F": 1,
               "paying_in_A": 0, "paying_in_B": 0, "paying_in_C": 0, "paying_in_D": 0, "paying_in_E": 0, "paying_in_F": 0},
    "context": {"goal_avg_unique_opens": 9_000, "goal_target": 10_000,
                "last_whole_list_edition": {"date": "2026-12-03", "recipients": 95_000, "unique_opens": 19_000},
                "june_2026_sunset_flow": {"email_1_sent": 2_000, "email_1_open_rate": 1.83,
                                          "email_2_sent": 1_800, "email_2_open_rate": 1.19}},
}

ROUND_EXPECTED = {
    "active": "100,000",
    "a": "3,000", "a_pct": "3.0%", "b": "10,000", "b_pct": "10.0%", "c": "10,000", "c_pct": "10.0%",
    "d": "1,000", "d_pct": "1.0%", "e": "3,000", "e_pct": "3.0%", "f": "2,000", "f_pct": "2.0%",
    "now": "13,000", "now_pct": "13.0%",                    # A + B
    "email_first": "16,000", "email_first_pct": "16.0%",    # C + D + E + F
    "def": "6,000",
    "rest": "71,000", "rest_pct": "71.0%",                  # 100,000 - 13,000 - 16,000
    "after1": "87,000",
    "after2_low": "71,000",                                 # everyone in the email-first groups leaves
    "after2_high": "72,000",                                # 5% stay: 87,000 - 15,200 = 71,800
    "stay_low": "200", "stay_high": "800",                  # 1% and 5% of 16,000 = 160 and 800, to the nearest 100
    "never": "30,000", "never_pct": "30.0%", "ever_pct": "70.0%",
    "never_too_new": "13,000",                              # 30,000 - (B, D, E, F = 16,000) - 1,000 in A
    "a_opened_once": "2,000", "a_open_rate": "25%",
    "silent_90": "45,000", "silent_90_pct": "45.0%", "silent_180": "25,000", "silent_90_180": "20,000",
    "silent180_outside": "600",                             # (12,500 - 12,000) + (10,100 - 10,000)
    "f_window_never": "14,000",
    "b_import_floor": "97",                                 # 250 of 10,000 not from the import channel: 97.5%
    "c_open_rate": "6%", "c_two": "20,000",
    "verified_clickers": "5,000", "verified_clickers_pct": "5.0%",
    "priv_active": "800", "priv_engaged_pct": "25%", "priv_core": "100",
    "buyers_b_to_f": "15", "tag_max": "115",                # 3 + 5 + 2 + 4 + 1, plus the 100 at image-blocking providers
    "ws_limit": "120,000", "ws_limit_nov": "110,000", "ws_others": "16,000", "ws_dating": "15,000",
    "ws_total": "116,000", "ws_pct": "96.7%", "ws_headroom": "4,000",
    "ws_after1": "103,000", "ws_after1_e": "100,000",
    "ws_after2": "87,000",                                  # 103,000 - 97% of 16,000 = 87,480
    "buyers": "200", "buyers_in_beehiiv": "180", "buyers_active": "150",
    "paying": "20", "paying_engaged": "15", "paying_never_new": "2", "paying_inactive": "2", "paying_invalid": "1",
    "paying_unreachable": "3", "paying_in_six": "0",
    "last_date": "2026-12-03", "last_opens": "19,000",
    "last_rate": "20.0%",                                   # 19,000 / 95,000
    "rate_without_b": "22.4%",                              # 19,000 / 85,000 = 22.35%
    "rate_without_all": "27.5%",                            # 19,000 / 69,000 = 27.54%
    "send_cut_pct": "19%",                                  # 16,000 / 85,000 = 18.8%
    "goal_now": "9,000", "goal_target": "10,000",
    "s1_sent": "2,000", "s1_rate": "1.83%", "s2_sent": "1,800", "s2_rate": "1.19%",
    "a_avg": "20", "b_avg": "40", "c_avg": "50", "d_avg": "30", "e_avg": "30", "f_avg": "15",
    "b_delivered": "400,000",
    "buyers_in_a": "2", "buyers_in_b": "3", "buyers_in_c": "5", "buyers_in_d": "2", "buyers_in_e": "4", "buyers_in_f": "1",
}


def awkward():
    """A second list, 7,777 people, whose shares do not come out round, plus two paying members inside a group."""
    d = copy.deepcopy(ROUND)
    d["P0"]["n"] = 7_777
    d["P1"] = {"n": 333, "lifetime_open_rate": 24.6}
    d["P12"]["n"] = 111
    for probe, size in {"B": 1_111, "C": 999, "S2": 77, "B2": 222, "W2": 111}.items():
        d[probe]["n"] = size
    d["Q4"]["n"] = 5_000
    d["kept_metrics"]["B"]["delivered"] = 44_000
    d["kept_metrics"]["D"]["delivered"] = 2_500
    d["workspace"] = {"max_subscriptions": 9_000, "max_subscriptions_on_2026_11_06": 8_000,
                      "other_publications_active": {"Dating App": 1_000, "Another": 123}}
    d["context"]["last_whole_list_edition"] = {"date": "2026-12-03", "recipients": 7_000, "unique_opens": 1_500}
    d["stripe"]["paying_in_B"] = 1
    d["stripe"]["paying_in_C"] = 1
    return d


AWKWARD_EXPECTED = {
    "a_pct": "4.3%",            # 333 / 7,777 = 4.28%
    "b_pct": "14.3%",           # 1,111 / 7,777 = 14.29%
    "c_pct": "12.8%",           # 999 / 7,777 = 12.85%
    "d_pct": "1.0%",            # 77 / 7,777 = 0.99%
    "e_pct": "2.9%",            # 222 / 7,777 = 2.85%
    "f_pct": "1.4%",            # 111 / 7,777 = 1.43%
    "now": "1,444", "now_pct": "18.6%",                  # 18.57%
    "email_first": "1,409", "email_first_pct": "18.1%",  # 999 + 77 + 222 + 111; 18.12%
    "def": "410",
    "rest": "4,924", "rest_pct": "63.3%",                # 7,777 - 1,444 - 1,409; 63.31%
    "after1": "6,333",
    "after2_low": "5,000", "after2_high": "5,000",       # 4,924 and 4,994, to the nearest 1,000
    "stay_low": "0", "stay_high": "100",                 # 14 and 70, to the nearest 100
    "never": "2,777", "never_pct": "35.7%", "ever_pct": "64.3%",
    "never_too_new": "1,145",                            # 2,777 - (1,111 + 77 + 222 + 111) - 111
    "a_opened_once": "222", "a_open_rate": "25%",
    "b_avg": "40",              # 44,000 / 1,111 = 39.6
    "d_avg": "32",              # 2,500 / 77 = 32.5 (32.47)
    "ws_others": "1,123", "ws_total": "8,900", "ws_pct": "98.9%", "ws_headroom": "100",
    "ws_after1": "7,456", "ws_after1_e": "7,234",
    "ws_after2": "6,000",       # 7,456 - 97% of 1,409 = 6,089
    "last_rate": "21.4%",       # 1,500 / 7,000
    "rate_without_b": "25.5%",  # 1,500 / 5,889 = 25.47%
    "rate_without_all": "33.5%",  # 1,500 / 4,480 = 33.48%
    "send_cut_pct": "24%",      # 1,409 / 5,889 = 23.9%
    "paying_in_six": "2",
}


def as_int(text):
    return int(text.replace(",", ""))


@pytest.mark.parametrize("data,expected", [(ROUND, ROUND_EXPECTED), (awkward(), AWKWARD_EXPECTED)],
                         ids=["round numbers", "awkward numbers"])
def test_figures_match_the_hand_worked_answers(data, expected):
    got = b.figures(data)
    assert {k: got[k] for k in expected} == expected


def test_every_figure_is_a_display_string():
    assert all(isinstance(v, str) for v in b.figures(ROUND).values())


def test_number_helpers():
    assert b.n(1234.4) == "1,234" and b.n(999.6) == "1,000" and b.n(0) == "0"
    assert b.pct(1, 8) == "12.5%" and b.pct(1, 3, 0) == "33%" and b.pct(2, 3) == "66.7%"
    assert b.near(486_145, 1000) == "486,000" and b.near(1_103, 100) == "1,100" and b.near(49, 100) == "0"


def test_fill_replaces_every_placeholder_and_leaves_other_text_alone():
    assert b.fill("A {{x}} and {{y_2}}, then {{x}} again. {: #rec-1 }", {"x": "1", "y_2": "two"}) == \
        "A 1 and two, then 1 again. {: #rec-1 }"


def test_fill_refuses_an_unknown_figure():
    with pytest.raises(KeyError):
        b.fill("There are {{no_such_figure}} people.", {"x": "1"})


# ---------------------------------------------------------------- the real plan and the real counts

REAL = json.loads(b.DATA.read_text())


def test_real_plan_fills_every_placeholder_and_has_no_dashes():
    md = b.plan_markdown()
    assert "{{" not in md and "}}" not in md
    assert "—" not in md and "–" not in md                          # no em or en dashes anywhere (Igor's rule)
    assert md.splitlines()[0].startswith("# ")


def test_real_plan_follows_the_ideas_format():
    """Igor's rule for suggestions: at least 5, each with the case for and against and a score, highest first."""
    md = b.plan_markdown()
    recs = recommendations(md)
    assert len(recs) >= 5
    assert [num for num, _, _ in recs] == list(range(1, len(recs) + 1))
    scores = [s for _, _, s in recs]
    assert scores == sorted(scores, reverse=True) and all(1 <= s <= 10 for s in scores)
    blocks = re.split(r"^### \d+\. ", md, flags=re.M)[1:]
    assert len(blocks) == len(recs)
    for block in blocks:
        body = block.split("\n## ")[0]
        assert all(label in body for label in ("**What it is.**", "**For.**", "**Against.**")), body.splitlines()[0]


def test_real_groups_and_the_untouched_rest_add_up_to_the_list():
    f = b.figures(REAL)
    assert sum(as_int(f[k]) for k in "abcdef") == as_int(f["now"]) + as_int(f["email_first"])
    assert as_int(f["now"]) + as_int(f["email_first"]) + as_int(f["rest"]) == as_int(f["active"])
    assert as_int(f["after1"]) == as_int(f["active"]) - as_int(f["now"])


def test_real_counts_support_what_the_plan_says_it_checked():
    """The 'What I checked' section quotes these reconciliations; if a recount breaks one, the text must change."""
    n = {k: v["n"] for k, v in REAL.items() if isinstance(v, dict) and "n" in v}
    assert n["P8"] + n["P9"] == n["P4"]                             # never-engaged + lapsed = silent 365 days
    assert abs(n["B"] + n["S2"] - n["T2"]) <= 5                     # B and D are the two halves of one group
    st = REAL["stripe"]
    for group, kept in REAL["kept"].items():                        # a second beehiiv endpoint gave the same sizes
        assert st["results_endpoint_member_counts"][group] == n[kept["probe"]]
    assert b.figures(REAL)["paying_in_six"] == "0"                  # no paying member is in a cleanup group
    assert (st["current_paying_active_engaged"] + st["current_paying_active_never_opened_newer"]
            + st["current_paying_beehiiv_inactive"] + st["current_paying_beehiiv_invalid"]) == st["current_paying_subscribers"]


def test_build_writes_a_page_with_timestamp_anchors_and_the_three_sized_tables(tmp_path, monkeypatch):
    monkeypatch.setattr(b, "OUT", tmp_path / "plan.html")           # never rewrite the real report from a test
    html = b.build().read_text()
    assert re.search(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}[ap]m · ", html)
    assert "nobody has been removed" in html
    for num, _, _ in recommendations(b.plan_markdown()):
        assert f'id="rec-{num}"' in html and f'href="#rec-{num}"' in html
    for wrapper in ("practice", "groups", "numbers"):               # Markdown inside the div must become a table
        assert re.search(rf'<div class="{wrapper}">\s*<table>', html)
    assert html.count("<table>") == 4                               # those three + the glance table


def with_outcome(data, deleted, unsubscribed, active_after, hidden_in_b):
    d = json.loads(json.dumps(data))
    d["outcome_2026_12_11"] = {"group_A_deleted": deleted, "group_B_unsubscribed": unsubscribed, "active_after_14_26_utc": active_after}
    d["AB"] = {"member_check": {"Q1_in_B": hidden_in_b}}
    return d


@pytest.mark.parametrize("data,expected", [
    # round: 3,000 + 10,000 = 13,000 gone; 87,000 left + 16,000 in other publications = 103,000; 120,000 - 103,000 = 17,000 free
    (with_outcome(ROUND, 3_000, 10_000, 87_000, 50),
     {"done_a": "3,000", "done_b": "10,000", "done_total": "13,000", "active_after": "87,000",
      "ws_after_done": "103,000", "ws_free_done": "17,000", "priv_in_b": "50"}),
    # awkward: 123 + 1,321 = 1,444 gone; 6,333 left + 1,123 elsewhere = 7,456; 9,000 - 7,456 = 1,544 free
    (with_outcome(awkward(), 123, 1_321, 6_333, 7),
     {"done_a": "123", "done_b": "1,321", "done_total": "1,444", "active_after": "6,333",
      "ws_after_done": "7,456", "ws_free_done": "1,544", "priv_in_b": "7"}),
], ids=["round numbers", "awkward numbers"])
def test_outcome_figures_match_the_hand_worked_answers(data, expected):
    assert b.outcome_figures(data) == expected


def test_no_outcome_block_means_no_outcome_figures():
    assert b.outcome_figures(ROUND) == {}


def test_real_outcome_adds_up_to_the_combined_segment():
    """The people removed on Dec 11 are the combined segment, and the active list fell by about that many."""
    o = REAL["outcome_2026_12_11"]
    assert o["group_A_deleted"] + o["group_B_unsubscribed"] == REAL["AB"]["n"]
    fall = REAL["P0"]["n"] - o["active_after_14_26_utc"]
    assert abs(fall - REAL["AB"]["n"]) <= 500                          # sign-ups and ordinary unsubscribes of a few hours
