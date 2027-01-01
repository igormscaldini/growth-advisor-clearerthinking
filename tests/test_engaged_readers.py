"""Engaged readers, January against December 2026 (reports/engaged_readers_2027-01-01_src/).

The answer is arithmetic on segment sizes, so the tests build small populations where every person's sends
and opens are known, count the segments the way beehiiv would, and compare the result with a count made
person by person (the simplest valid analysis: opens / sends >= 25%).
"""
import importlib.util
import itertools
import json
import pathlib
import random
import re

import pytest

SRC = pathlib.Path(__file__).resolve().parents[1] / "reports" / "engaged_readers_2027-01-01_src"


def _load(name):
    spec = importlib.util.spec_from_file_location(f"engaged_readers_{name}", SRC / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


answer = _load("answer")
rules = _load("rules")

JAN = {"narrow": ["1", "3", "6", "7"], "wide": ["2", "4", "5"]}
DEC = {"narrow": ["1", "4", "5", "7"], "wide": ["2", "3", "6", "8"]}


# ---- a person is (sent, opened), two sets of edition labels -------------------------------------------------

def person(sent, opened=""):
    return set(sent), set(opened)


def engaged_directly(people):
    return sum(1 for sent, opened in people if sent and len(opened) / len(sent) >= 0.25)


def segment_counts(people, shape):
    """What the beehiiv segments would return for this population."""
    narrow, wide = shape["narrow"], shape["wide"]
    posts = sorted(narrow + wide)
    single = {p: [(s, o) for s, o in people if o == {p}] for p in posts}
    n_narrow = lambda sent: len(sent & set(narrow))
    return {
        **shape,
        "any": sum(1 for _, o in people if o),
        "only": {p: len(single[p]) for p in posts},
        "only_no_narrow": {p: sum(1 for s, _ in single[p] if n_narrow(s) == 0) for p in wide},
        "only_all_narrow": {p: sum(1 for s, _ in single[p] if n_narrow(s) == 4) for p in posts},
        "only_narrow2plus": {p: sum(1 for s, _ in single[p] if n_narrow(s) >= 2) for p in wide},
        # January's probes: edition 4 per opener, editions 2 and 5 as pools of everyone
        "only_narrow2plus_not_sent": {"4": {p: sum(1 for s, _ in single[p] if n_narrow(s) >= 2 and "4" not in s)
                                            for p in wide if p != "4"}},
        "narrow2plus_not_sent": {q: sum(1 for s, _ in people if n_narrow(s) >= 2 and q not in s)
                                 for q in wide if q != "4"},
        "all_narrow_no_wide": sum(1 for s, _ in people if n_narrow(s) == 4 and not s & set(wide)),
    }


def random_people(shape, n, seed, open_chance):
    rng = random.Random(seed)
    posts = shape["narrow"] + shape["wide"]
    people = []
    for _ in range(n):
        sent = {p for p in posts if rng.random() < 0.7}
        people.append((sent, {p for p in sent if rng.random() < open_chance}))
    return people


# ---- hand-worked cases ----------------------------------------------------------------------------------

def test_december_by_hand():
    people = [
        person("2368", "2"),        # whole list only, 1 of 4: engaged (exactly 25%)
        person("2368", ""),         # opened nothing
        person("12345678", "2"),    # everything, 1 of 8: not engaged
        person("12345678", "15"),   # everything, 2 of 8: engaged (exactly 25%)
        person("12345678", "123"),  # 3 of 8: engaged
    ]
    result = answer.december(segment_counts(people, DEC))
    assert result == {"opened_any": 4, "exactly_one": 2, "two_or_more": 2, "one_open_enough": 1, "engaged": 3}
    assert engaged_directly(people) == 3


def test_january_by_hand():
    people = [
        person("245", "2"),       # whole list only, 1 of 3: engaged, sure
        person("2451", "4"),      # one narrow edition, 1 of 4: engaged, sure
        person("1234567", "2"),   # everything, 1 of 7: not engaged
        person("1234567", "7"),   # everything, 1 of 7: not engaged
        person("1234567", "16"),  # 2 of 7: engaged
        person("13", "1"),        # two narrow editions and nothing else, 1 of 2: engaged, but unsettled for the counts
        person("2513", "5"),      # two narrow, not sent edition 4, 1 of 4: engaged, unsettled
    ]
    result = answer.january(segment_counts(people, JAN))
    assert result["two_or_more"] == 1
    assert result["one_open_enough"] == 2
    assert result["floor"] == 3
    # the probes count the "13" person three times (narrow single opener, not sent 2, not sent 5) and the "2513"
    # person once (not sent 4); only two single openers are left to settle (6, less 2 sure, less 2 sent everything)
    assert result["unsettled"] == 2
    assert result["floor"] <= engaged_directly(people) == 5 <= result["ceiling"]


# ---- populations built to give a known answer --------------------------------------------------------------

@pytest.mark.parametrize("shape, function", [(JAN, answer.january), (DEC, answer.december)])
def test_nobody_opens_means_nobody_is_engaged(shape, function):
    people = random_people(shape, 400, seed=1, open_chance=0.0)
    result = function(segment_counts(people, shape))
    assert engaged_directly(people) == 0
    assert result.get("engaged", result.get("ceiling")) == 0


@pytest.mark.parametrize("shape, function", [(JAN, answer.january), (DEC, answer.december)])
def test_everybody_opens_everything(shape, function):
    posts = shape["narrow"] + shape["wide"]
    people = [person(posts, posts) for _ in range(50)] + [person(shape["wide"], shape["wide"]) for _ in range(30)]
    result = function(segment_counts(people, shape))
    assert engaged_directly(people) == 80
    assert result.get("engaged", result.get("floor")) == 80


@pytest.mark.parametrize("seed", range(8))
@pytest.mark.parametrize("open_chance", [0.05, 0.2, 0.5])
def test_january_bounds_hold_on_any_population(seed, open_chance):
    people = random_people(JAN, 600, seed, open_chance)
    result = answer.january(segment_counts(people, JAN))
    assert result["floor"] <= engaged_directly(people) <= result["ceiling"]


@pytest.mark.parametrize("seed", range(8))
def test_december_is_a_floor_on_any_population(seed):
    people = random_people(DEC, 600, seed, open_chance=0.2)
    assert answer.december(segment_counts(people, DEC))["engaged"] <= engaged_directly(people)


@pytest.mark.parametrize("seed", range(8))
def test_december_is_exact_when_everyone_gets_the_whole_list_sends(seed):
    rng = random.Random(seed)
    people = []
    for _ in range(600):
        sent = set(DEC["wide"]) | ({p for p in DEC["narrow"] if rng.random() < 0.6} if rng.random() < 0.3 else set())
        people.append((sent, {p for p in sent if rng.random() < 0.15}))
    assert answer.december(segment_counts(people, DEC))["engaged"] == engaged_directly(people)


def test_january_refuses_a_count_set_with_a_hole():
    counts = segment_counts([person("245", "2")], JAN)
    del counts["narrow2plus_not_sent"]["5"]
    with pytest.raises(ValueError):
        answer.january(counts)


# ---- the segment rules -----------------------------------------------------------------------------------

def _holds(groups, sent):
    return all(any(post in sent for post in re.findall(r"post_email_event\('(\w+)'\)", group)) for group in groups)


@pytest.mark.parametrize("k", [1, 2, 3, 4])
def test_at_least_k_sent_is_right_for_every_combination(k):
    posts = ["a", "b", "c", "d"]
    groups = rules.at_least(k, posts)
    for size in range(5):
        for sent in itertools.combinations(posts, size):
            assert _holds(groups, set(sent)) == (size >= k)


def test_rule_shapes_and_the_condition_limit():
    posts = [f"post_{i}" for i in range(7)]
    rule = rules.opened_any(posts, "2025-12-01")
    assert rule.startswith("signup_date < DATE '2025-12-01' AND (") and rule.count(" OR ") == 6
    only = rules.opened_only("post_2", posts, "2025-12-01", extra=rules.at_least(2, posts[:4]))
    assert only.count("NOT post_email_event") == 6 and "NOT post_email_event('post_2')" not in only
    # the widest rule used: tenure + the opened edition + 6 not opened + "sent 2 of the 4 narrow" (4 groups of 3)
    assert rules.conditions(only) == 1 + 1 + 6 + 12 == rules.MAX_CONDITIONS


# ---- the real counts -------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def counts():
    return json.loads((SRC / "counts.json").read_text())


def test_real_counts_are_consistent(counts):
    for month in (counts["jan"], counts["dec"]):
        assert set(month["only"]) == set(month["narrow"] + month["wide"])
        assert sum(month["only"].values()) < month["any"]
        for post, n in month["only_no_narrow"].items():
            assert post in month["wide"] and n <= month["only"][post]
    jan = counts["jan"]
    for post in jan["wide"]:
        assert jan["only_all_narrow"][post] <= jan["only_narrow2plus"][post]
        assert jan["only_no_narrow"][post] + jan["only_narrow2plus"][post] <= jan["only"][post]


def test_real_answer(counts):
    jan, dec = answer.january(counts["jan"]), answer.december(counts["dec"])
    assert jan["floor"] <= jan["ceiling"] and (jan["ceiling"] - jan["floor"]) / jan["floor"] < 0.03
    # December against beehiiv's own counter (open rate over 31 days, every post): within 0.1%
    own = counts["dec"]["beehiiv_31_days"]["open_rate_25_plus"]
    assert abs(dec["engaged"] - own) / own < 0.001
    # and its parts sit under beehiiv's counters, which also count the month's smaller sends
    assert dec["two_or_more"] <= counts["dec"]["beehiiv_31_days"]["opens_2_plus"]
    assert dec["opened_any"] <= counts["dec"]["beehiiv_31_days"]["opens_1_plus"]


def test_public_counts_hold_no_personal_data(counts):
    text = json.dumps(counts)
    assert "@" not in text and "sub_" not in text
