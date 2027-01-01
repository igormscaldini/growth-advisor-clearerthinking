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


def engaged_directly(people, bar=0.25):
    return sum(1 for sent, opened in people if sent and len(opened) / len(sent) >= bar)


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
        "only_narrow3plus": {p: sum(1 for s, _ in single[p] if n_narrow(s) >= 3) for p in posts},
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


# ---- the follow-up definitions: one open in five, and two that a single open cannot meet -------------------

def test_january_at_one_in_five_by_hand():
    everything = "1234567"
    people = [
        person(everything, "12"),   # two opens: engaged
        person("245", "2"),         # one open of three sent: engaged
        person("13245", "4"),       # one of five, exactly 20%: engaged
        person("136245", "5"),      # three narrow and every whole-list edition, one of six: not engaged
        person("13624", "2"),       # three narrow, missed edition 5, one of five: engaged
        person(everything, "7"),    # one of seven: not engaged
        person("13672", "1"),       # four narrow, missed editions 4 and 5, one of five: engaged
        person(everything),         # opened nothing
    ]
    assert engaged_directly(people, 0.2) == 5
    got = answer.january_one_in_five(segment_counts(people, JAN))
    # sure: the two-opens reader and the two single openers sent at most two narrow editions
    assert got["two_or_more"] == 1 and got["one_open_enough"] == 2 and got["floor"] == 3
    # unsettled: the two sent exactly three narrow editions, and the two in the "not sent edition 5" pool
    assert got["unsettled"] == 4 and got["ceiling"] == 7


def test_january_at_one_in_five_with_nobody_opening():
    got = answer.january_one_in_five(segment_counts([person("1234567")] * 5 + [person("13")], JAN))
    assert got["floor"] == got["ceiling"] == 0


@pytest.mark.parametrize("seed", range(8))
@pytest.mark.parametrize("open_chance", [0.05, 0.2, 0.5])
def test_january_at_one_in_five_bounds_hold_on_any_population(seed, open_chance):
    people = random_people(JAN, 400, seed, open_chance)
    got = answer.january_one_in_five(segment_counts(people, JAN))
    assert got["floor"] <= engaged_directly(people, 0.2) <= got["ceiling"]
    # a lower bar can only add people
    assert got["floor"] >= answer.january(segment_counts(people, JAN))["floor"]


@pytest.mark.parametrize("seed", range(8))
def test_overlaps_against_a_count_person_by_person(seed):
    rng = random.Random(seed)
    people = [{m for m in "abc" if rng.random() < 0.4} for _ in range(300)]
    size = lambda *months: sum(1 for p in people if set(months) <= p)
    either = sum(1 for p in people if p & {"a", "b"})
    assert answer.both(size("a"), size("b"), either) == size("a", "b")
    assert (answer.two_of_three(size("a", "b"), size("a", "c"), size("b", "c"), size("a", "b", "c"))
            == sum(1 for p in people if len(p) >= 2))


def test_overlaps_by_hand():
    # 10 read in the first month, 8 in the second, 12 in either: 6 read in both
    assert answer.both(10, 8, 12) == 6
    # pairs 5, 4 and 6 with 3 people in all three: 2 + 1 + 3 only in one pair, plus the 3
    assert answer.two_of_three(5, 4, 6, 3) == 9


def test_opened_in_each_month_rule():
    months = [["post_a", "post_b"], ["post_c"], ["post_d", "post_e", "post_f"]]
    rule = rules.opened_in_each(months, "2026-11-01")
    assert rule == ("signup_date < DATE '2026-11-01'"
                    " AND (post_email_event('post_a') = 'opened' OR post_email_event('post_b') = 'opened')"
                    " AND post_email_event('post_c') = 'opened'"
                    " AND (post_email_event('post_d') = 'opened' OR post_email_event('post_e') = 'opened'"
                    " OR post_email_event('post_f') = 'opened')")
    assert rules.conditions(rule) == 7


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


def test_real_follow_up_counts(counts):
    jan25, jan20 = answer.january(counts["jan"]), answer.january_one_in_five(counts["jan"])
    assert jan25["floor"] <= jan20["floor"] <= jan20["ceiling"] and jan20["unsettled"] / jan20["floor"] < 0.03
    for post, n in counts["jan"]["only_narrow3plus"].items():
        assert counts["jan"]["only_all_narrow"][post] <= n <= counts["jan"]["only"][post]
    follow = counts["follow_up_definitions"]
    own = counts["dec"]["beehiiv_31_days"]
    assert own["open_rate_25_plus"] <= follow["one_in_five"]["dec_beehiiv_31_days"] <= own["opens_1_plus"]

    sixty = follow["sixty_days"]
    for month in (sixty["jan"], sixty["dec"]):
        # the direct count of "opened in both months" against first + second - either: within 0.1%
        check = answer.both(month["first_month"], month["second_month"], month["any"])
        assert abs(check - month["both_months"]) / month["both_months"] < 0.001
        assert max(month["first_month"], month["second_month"]) <= month["any"]
    jan = sixty["jan"]
    assert len(jan["only"]) == sum(jan["sends"].values())
    # the only open in 17 sends is also the only open among January's seven editions
    for index, edition in jan["january_editions"].items():
        assert jan["only"][index] <= counts["jan"]["only"][edition]
    # reading in both months takes two opens, so that group sits inside "two or more opens"
    assert jan["both_months"] <= answer.two_or_more(jan) <= jan["any"]
    dec, own61 = sixty["dec"], sixty["dec"]["beehiiv_61_days"]
    assert dec["both_months"] <= own61["opens_2_plus"] <= own61["opens_1_plus"]
    assert dec["any"] <= own61["opens_1_plus"] <= dec["any"] * 1.02  # the counter also counts the small sends
    assert own61["opens_2_plus_still_active"] <= own61["opens_2_plus"]

    for period in (follow["six_widest_sends_a_month"][m] for m in ("jan", "dec")):
        assert period["all_three"] <= min(period["first_second"], period["first_third"], period["second_third"])
        assert answer.two_of_three(**period) >= period["second_third"]


def test_next_year_goal_by_hand():
    # 206,437 + 50% = 309,655.5, and the nearest 10,000 is 310,000
    assert answer.next_year_goal(206_437) == 310_000
    assert answer.next_year_goal(200_000) == 300_000           # 300,000 exactly
    assert answer.next_year_goal(203_333) == 300_000           # 304,999.5 rounds down
    assert answer.next_year_goal(210_000) == 320_000           # 315,000: a half rounds up
    assert answer.next_year_goal(100, growth=0.2, step=50) == 100   # 120 is nearer 100 than 150
    assert answer.next_year_goal(100, growth=0.3, step=50) == 150   # 130 is nearer 150
    assert answer.next_year_goal(1_000, growth=0, step=10) == 1_000
    assert answer.next_year_goal(0) == 0
    assert isinstance(answer.next_year_goal(206_437), int)


def test_real_chosen_definition(counts):
    chosen = counts["chosen_definition"]
    # the live segment against the one-off count made 40 minutes earlier with the same rule: within 1%
    earlier = counts["follow_up_definitions"]["sixty_days"]["dec"]["beehiiv_61_days"]["opens_2_plus_still_active"]
    assert abs(chosen["members"] - earlier) / earlier < 0.01
    # current subscribers only, so under the count that also holds people who left since
    assert chosen["members"] <= counts["follow_up_definitions"]["sixty_days"]["dec"]["beehiiv_61_days"]["opens_2_plus"]
    goal = chosen["goal_2027"]
    assert goal["exact"] == chosen["members"] * (1 + goal["growth"])
    assert goal["target"] == answer.next_year_goal(chosen["members"], goal["growth"]) == 310_000
    assert chosen["members"] >= chosen["goal_2026"] == 200_000
    for part in ("status = 'active'", "signup_date <=", "unique_opens(", ">= 2"):
        assert part in chosen["where"]


def test_public_counts_hold_no_personal_data(counts):
    text = json.dumps(counts)
    assert "@" not in text and "sub_" not in text
