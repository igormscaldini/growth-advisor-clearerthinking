"""The year's numeric targets: the one place Python code reads them from.

GOALS.md holds the definitions and the wording and stays the reference for people. The Vercel
dashboard keeps the same numbers in frontend/lib/goals.ts. tests/test_goals_in_step.py fails when
any of the three differs, so a target is changed in all three together.
"""
from __future__ import annotations

import re
from datetime import date

GOAL_YEAR = 2027

# Igor's 2027 goals (set in the 2026 review deck, 2026-12-31; engaged subscribers added 2027-01-01, opens lowered the same day).
GOAL_TARGETS = {
    "gross_revenue_ytd_usd": 180_000,        # the year's total revenue: Stripe gross + that year's manual lines
    "mrr_usd": 10_000,
    "newsletter_subscribers": 1_000_000,     # active subscribers in beehiiv
    "avg_unique_opens_per_campaign": 150_000,   # 200,000 in the first version of the 2026 review; lowered by Igor on 2027-01-01
    "engaged_subscribers": 310_000,          # the 2026 result + 50%, rounded to the nearest 10,000
}

# Followed in the weekly letter without a 2027 target: the two 2026 goals that were not carried over.
TRACKED_WITHOUT_TARGET = ("active_subscribers", "personality_test_google_position")

# How much of GOALS.md the emails hand to the model (the letter, the weekly read, the SEO email). The
# whole file has to fit, or a goal is cut off mid-sentence: tests/test_goals_in_step.py checks it.
GOALS_MD_MAX_CHARS = 8_000


def goal_year_days(day: date, year: int = GOAL_YEAR) -> tuple[date, date] | None:
    """The days of the goal year that count on `day`, both ends included: January 1 of that year up
    to `day`, and never past December 31. None when the year has not begun on `day`.

    The year is the goals' year, not the year of `day`. The two differ every January 1, when the
    Friday letter reports on a week that ended on December 31: counting from the January 1 of that
    day's own year set the whole of 2026 against the 2027 target in the letter of 2027-01-01."""
    start, end = date(year, 1, 1), min(day, date(year, 12, 31))
    return (start, end) if end >= start else None


def goals_section(goals_md: str, year: int) -> str:
    """The part of GOALS.md under the "## <year> ..." heading, up to the next "## " heading ("" when
    there is none). GOALS.md holds the working goals of the year and, below them, last year's."""
    found = re.search(rf"^## {year}\b.*?$(.*?)(?=^## |\Z)", goals_md, flags=re.M | re.S)
    return found.group(1) if found else ""


def goal_targets(goals_md: str) -> list:
    """The numbered targets of GOALS.md, in order: [(headline text, first number in it)]."""
    out = []
    for headline in re.findall(r"^\d+\.\s+\*\*(.+?)\*\*", goals_md, flags=re.M):
        number = re.search(r"\d[\d,]*(?:\.\d+)?", headline)
        out.append((headline, float(number.group().replace(",", "")) if number else None))
    return out
