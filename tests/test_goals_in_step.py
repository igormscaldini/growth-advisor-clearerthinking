"""The year's targets live in three places: GOALS.md (for people), goals.py (the weekly letter and
every other Python reader) and frontend/lib/goals.ts (the dashboard). These tests fail when they
differ, so a target is changed in all three together. They also hold the engaged-subscribers goal to
the rule it was set by and the beehiiv segment's name to the one the code looks for.
"""
import importlib.util
import json
import pathlib
import re

import pytest

import data_layer
import goals

ROOT = pathlib.Path(__file__).resolve().parents[1]
ENGAGED_SRC = ROOT / "reports" / "engaged_readers_2027-01-01_src"

# the words that tell which numbered line of GOALS.md belongs to which key
HEADLINE_WORDS = {
    "gross_revenue_ytd_usd": "total revenue",
    "mrr_usd": "MRR",
    "newsletter_subscribers": "newsletter subscribers",
    "avg_unique_opens_per_campaign": "unique opens per campaign",
    "engaged_subscribers": "engaged subscribers",
}


def ts_goals(source: str) -> tuple:
    """(GOAL_YEAR, GOAL_TARGETS) as written in the dashboard's goals.ts."""
    year = re.search(r"^export const GOAL_YEAR = (\d+);", source, flags=re.M)
    block = re.search(r"^export const GOAL_TARGETS = \{(.*?)^\};", source, flags=re.M | re.S)
    if not year or not block:
        raise ValueError("GOAL_YEAR or GOAL_TARGETS not found")
    pairs = re.findall(r"^\s*(\w+):\s*([\d_]+),?\s*$", block.group(1), flags=re.M)
    return int(year.group(1)), {key: int(number.replace("_", "")) for key, number in pairs}


def md_goals(goals_md: str, year: int) -> dict:
    """{key: target} from the numbered lines under that year's heading of GOALS.md."""
    lines = goals.goal_targets(goals.goals_section(goals_md, year))
    out = {}
    for key, words in HEADLINE_WORDS.items():
        found = [number for headline, number in lines if words in headline]
        assert len(found) == 1, f"{words!r}: {len(found)} numbered lines in the {year} section"
        out[key] = found[0]
    assert len(lines) == len(out), "a numbered line of GOALS.md has no key here"
    return out


@pytest.fixture(scope="module")
def goals_md():
    return (ROOT / "GOALS.md").read_text()


@pytest.fixture(scope="module")
def chosen():
    return json.loads((ENGAGED_SRC / "counts.json").read_text())["chosen_definition"]


# ---- the two readers, on text written here ----

def test_ts_goals_by_hand():
    source = (
        "import type { Snapshot } from './snapshot';\n"
        "export const GOAL_YEAR = 2030;\n\n"
        "export const GOAL_TARGETS = {\n  mrr_usd: 12_500,\n  engaged_subscribers: 40,\n};\n\n"
        "export const OTHER = {\n  mrr_usd: 1,\n};\n"
    )
    assert ts_goals(source) == (2030, {"mrr_usd": 12500, "engaged_subscribers": 40})
    with pytest.raises(ValueError):
        ts_goals("export const GOAL_YEAR = 2030;\n")
    with pytest.raises(ValueError):
        ts_goals("export const GOAL_TARGETS = {\n  a: 1,\n};\n")


def test_md_goals_by_hand():
    text = (
        "# Goals\n\n## 2030 targets\n\n"
        "1. **$5 total revenue**\n   - 2029 result: $999\n"
        "2. **$1,250 MRR**\n"
        "3. **30 newsletter subscribers**\n"
        "4. **20 average unique opens per campaign**\n"
        "5. **10 engaged subscribers**\n\n"
        "## 2029 targets\n\n1. **$777 total revenue**\n"
    )
    assert md_goals(text, 2030) == {"gross_revenue_ytd_usd": 5.0, "mrr_usd": 1250.0, "newsletter_subscribers": 30.0,
                                    "avg_unique_opens_per_campaign": 20.0, "engaged_subscribers": 10.0}
    with pytest.raises(AssertionError):        # a year whose section lacks the five lines
        md_goals(text, 2029)
    with pytest.raises(AssertionError):        # a sixth numbered line nobody mapped
        md_goals(text.replace("\n\n## 2029", "\n6. **3 new things**\n\n## 2029"), 2030)


# ---- the real files ----

def test_every_key_has_its_headline_words():
    assert set(HEADLINE_WORDS) == set(goals.GOAL_TARGETS)


def test_goals_md_equals_goals_py(goals_md):
    assert md_goals(goals_md, goals.GOAL_YEAR) == {key: float(value) for key, value in goals.GOAL_TARGETS.items()}


def test_dashboard_equals_goals_py():
    year, targets = ts_goals((ROOT / "frontend" / "lib" / "goals.ts").read_text())
    assert year == goals.GOAL_YEAR
    assert targets == goals.GOAL_TARGETS


def test_the_emails_are_given_the_whole_goals_file(goals_md):
    # the letter, the weekly read and the SEO email cut GOALS.md at this length: nothing may be lost
    assert len(goals_md) <= goals.GOALS_MD_MAX_CHARS
    for reader in ("weekly_advisor.py", "weekly_reading.py", "seo_advisor.py"):
        source = (ROOT / reader).read_text()
        assert "read_text()[:GOALS_MD_MAX_CHARS]" in source, reader
        assert not re.search(r"GOALS|goals_text|gp\.read_text", "".join(re.findall(r".*read_text\(\)\[:\d+\].*", source))), reader


def test_followed_figures_have_no_target():
    assert not set(goals.TRACKED_WITHOUT_TARGET) & set(goals.GOAL_TARGETS)


def test_engaged_target_is_last_years_result_plus_half(chosen, goals_md):
    spec = importlib.util.spec_from_file_location("engaged_readers_answer_for_goals", ENGAGED_SRC / "answer.py")
    answer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(answer)
    target = answer.next_year_goal(chosen["members"], chosen["goal_2027"]["growth"])
    assert target == chosen["goal_2027"]["target"] == goals.GOAL_TARGETS["engaged_subscribers"]
    assert chosen["goal_2027"]["exact"] == chosen["members"] * (1 + chosen["goal_2027"]["growth"])
    assert f"{chosen['members']:,}" in goals.goals_section(goals_md, goals.GOAL_YEAR)


def test_engaged_segment_has_one_name(chosen, goals_md):
    assert data_layer.ENGAGED_SEGMENT == chosen["segment_name"]
    section = goals.goals_section(goals_md, goals.GOAL_YEAR)
    assert f'"{data_layer.ENGAGED_SEGMENT}"' in section
    assert chosen["where"] in section
