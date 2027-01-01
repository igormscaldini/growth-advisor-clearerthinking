"""Engaged readers in January and December 2026, worked out from the segment sizes in counts.json.

Run: .venv/bin/python reports/engaged_readers_2027-01-01_src/answer.py

Someone with two or more opens is always engaged (2 of at most 8 editions is 25%). Someone with exactly one
open is engaged only when they were sent four editions or fewer, and beehiiv cannot count "sent k editions"
directly, so that group is settled from what can be counted:

- December: every article went to the whole list, so a single opener who was sent no narrow (One Helpful Idea
  audience) edition was sent at most four. That is a floor; beehiiv's own 31-day open-rate counter checks it.
- January: the whole-list editions were three, so a single opener of one of them who was sent at most one
  narrow edition was sent at most four (sure). A single opener who was sent all four narrow editions was sent
  five or more (never), unless they were sent no whole-list edition at all. Everyone else is unsettled and is
  bounded from above, which gives a floor and a ceiling.
"""
from __future__ import annotations

import json
import pathlib

HERE = pathlib.Path(__file__).parent


def two_or_more(month: dict) -> int:
    return month["any"] - sum(month["only"].values())


def december(d: dict) -> dict:
    """Floor of the engaged count when the month has four whole-list and four narrow editions."""
    sure = sum(d["only_no_narrow"].values())
    return {"opened_any": d["any"], "exactly_one": sum(d["only"].values()), "two_or_more": two_or_more(d),
            "one_open_enough": sure, "engaged": two_or_more(d) + sure}


def january(j: dict) -> dict:
    """Floor and ceiling of the engaged count when the month has three whole-list and four narrow editions."""
    wide, narrow, only = j["wide"], j["narrow"], j["only"]
    per_opener, pools = j["only_narrow2plus_not_sent"], j["narrow2plus_not_sent"]
    for missing in wide:  # every "was not sent this whole-list edition" case needs a count that bounds it
        others = [p for p in wide if p != missing]
        if missing not in pools and not all(p in per_opener.get(missing, {}) for p in others):
            raise ValueError(f"no count bounds the people who were not sent edition {missing}")

    sure = sum(only[p] - j["only_narrow2plus"][p] for p in wide)
    unsettled = (
        sum(n for by_opened in per_opener.values() for n in by_opened.values())  # 2+ narrow, missed a whole-list one
        + sum(pools.values())
        + j["all_narrow_no_wide"]  # four narrow editions and nothing else: exactly 25%
        + sum(only[p] - j["only_all_narrow"][p] for p in narrow)  # opened one narrow edition, sent 1 to 3 of them
    )
    # the bounds above count people whatever they opened, so they can exceed the single openers left to settle
    never = max(0, sum(j["only_all_narrow"].values()) - j["all_narrow_no_wide"])
    unsettled = min(unsettled, sum(only.values()) - sure - never)
    floor = two_or_more(j) + sure
    return {"opened_any": j["any"], "exactly_one": sum(only.values()), "two_or_more": two_or_more(j),
            "one_open_enough": sure, "unsettled": unsettled, "floor": floor, "ceiling": floor + unsettled}


def january_one_in_five(j: dict) -> dict:
    """January at one open in five (an open rate of 20% or more): a single opener passes when sent five or fewer.

    Sent at most two narrow editions: at most five in all, passes. Sent all four: six or seven in all, fails,
    unless two whole-list editions were missed, and any two of them include one whose "not sent" pool was counted.
    Sent exactly three: passes only when a whole-list edition was missed, which is not counted, so that group is
    the band between floor and ceiling.
    """
    three_plus, all_four = sum(j["only_narrow3plus"].values()), sum(j["only_all_narrow"].values())
    floor = two_or_more(j) + sum(j["only"].values()) - three_plus
    unsettled = (three_plus - all_four) + min(sum(j["narrow2plus_not_sent"].values()), all_four)
    return {"two_or_more": two_or_more(j), "one_open_enough": floor - two_or_more(j), "unsettled": unsettled,
            "floor": floor, "ceiling": floor + unsettled}


def both(first: int, second: int, either: int) -> int:
    """People in both of two groups, from the size of each and of their union."""
    return first + second - either


def two_of_three(first_second: int, first_third: int, second_third: int, all_three: int) -> int:
    """People in at least two of three groups, from the pairwise and the three-way overlaps."""
    return first_second + first_third + second_third - 2 * all_three


def change(before: float, after: float) -> float:
    return (after / before - 1) * 100


def next_year_goal(result: float, growth: float = 0.5, step: int = 10_000) -> int:
    """Igor's rule of 2027-01-01 for the 2027 goal: the year's result plus 50%, rounded to the nearest
    10,000 (a half rounds up)."""
    return int((result * (1 + growth) + step / 2) // step * step)


def chosen(c: dict) -> None:
    """The definition Igor chose (two or more opens in 60 days), as the live beehiiv segment counts it."""
    d = c["chosen_definition"]
    members, goal = d["members"], next_year_goal(d["members"], d["goal_2027"]["growth"])
    print(f"\nChosen: two or more opens in 60 days   {members:,} current subscribers ({d['read'][:20]}),"
          f" {members / d['goal_2026']:.0%} of the 2026 goal of {d['goal_2026']:,}")
    print(f"                         2027 goal: {members:,} + {d['goal_2027']['growth']:.0%} ="
          f" {members * (1 + d['goal_2027']['growth']):,.1f}, rounded to {goal:,} ({change(members, goal):+.1f}%)")


def follow_up(c: dict) -> None:
    """The definitions Igor asked about next: one open in five, and two that a single open cannot meet."""
    f, kept = c["follow_up_definitions"], c["calibration"]["jan08_opened_now"] / c["calibration"]["jan08_opened_stat"]
    jan, dec = january_one_in_five(c["jan"]), f["one_in_five"]["dec_beehiiv_31_days"]
    dec_single = dec - two_or_more(c["dec"])
    print(f"\nOne open in five (20%)   January {jan['floor']:,} to {jan['ceiling']:,} (up to {jan['ceiling'] / kept:,.0f}),"
          f" December {dec:,}: {change(jan['ceiling'], dec):+.1f}% to {change(jan['floor'], dec):+.1f}%")
    print(f"                         of whom opened exactly one edition: January {jan['one_open_enough']:,} to"
          f" {jan['one_open_enough'] + jan['unsettled']:,}, December about {dec_single:,} ({dec_single / dec:.0%})")
    sixty = f["sixty_days"]
    j2, d2 = two_or_more(sixty["jan"]), sixty["dec"]["beehiiv_61_days"]["opens_2_plus"]
    print(f"Two or more opens in 60 days   January {j2:,} (up to {j2 / kept:,.0f}), December {d2:,}:"
          f" {change(j2 / kept, d2):+.1f}% to {change(j2, d2):+.1f}%")
    jb, db = sixty["jan"]["both_months"], sixty["dec"]["both_months"]
    print(f"Opened in each of the two months   January {jb:,} (up to {jb / kept:,.0f}), December {db:,}:"
          f" {change(jb / kept, db):+.1f}% to {change(jb, db):+.1f}%")
    for month in ("jan", "dec"):
        m = sixty[month]
        print(f"                         check {month}: {m['first_month']:,} + {m['second_month']:,} - {m['any']:,}"
              f" = {both(m['first_month'], m['second_month'], m['any']):,} against {m['both_months']:,} counted")
    six = f["six_widest_sends_a_month"]
    print(f"Six widest sends a month (approximate)   in two of three months {two_of_three(**six['jan']):,} to"
          f" {two_of_three(**six['dec']):,}, in all three {six['jan']['all_three']:,} to {six['dec']['all_three']:,}")


def main() -> None:
    c = json.loads((HERE / "counts.json").read_text())
    jan, dec = january(c["jan"]), december(c["dec"])
    own = c["dec"]["beehiiv_31_days"]
    cal = c["calibration"]
    kept = cal["jan08_opened_now"] / cal["jan08_opened_stat"]
    print(f"January 2026   engaged {jan['floor']:,} to {jan['ceiling']:,}"
          f"   (2+ opens {jan['two_or_more']:,}, one open enough {jan['one_open_enough']:,}, unsettled {jan['unsettled']:,})")
    print(f"               records still in beehiiv: {kept:.1%} of that month's opens,"
          f" so up to {jan['ceiling'] / kept:,.0f}")
    print(f"December 2026  engaged {dec['engaged']:,}"
          f"   (2+ opens {dec['two_or_more']:,}, one open enough {dec['one_open_enough']:,})")
    print(f"               beehiiv's own 31-day counter: {own['open_rate_25_plus']:,}"
          f" ({own['open_rate_25_plus_still_active']:,} still subscribed)")
    print(f"Change         by the definition {change(jan['ceiling'], dec['engaged']):+.1f}% to {change(jan['floor'], dec['engaged']):+.1f}%")
    print(f"               2+ editions opened {change(jan['two_or_more'], dec['two_or_more']):+.1f}%,"
          f" any edition opened {change(jan['opened_any'], dec['opened_any']):+.1f}%,"
          f" exactly one {change(jan['exactly_one'], dec['exactly_one']):+.1f}%")
    follow_up(c)
    chosen(c)


if __name__ == "__main__":
    main()
