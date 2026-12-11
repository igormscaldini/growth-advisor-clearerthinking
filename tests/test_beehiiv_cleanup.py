"""Hand-checked cases for reports/beehiiv_cleanup_2026-12-11_src/analysis.py."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "cleanup_analysis", ROOT / "reports" / "beehiiv_cleanup_2026-12-11_src" / "analysis.py")
A = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(A)

NOW = 1_800_000_000
DAY = 86400


def row(age_days, received, opened=0, clicked=0, stripe=False, cf=None, channel="import"):
    return {"created": NOW - int(age_days * DAY), "st": [received, received, opened, clicked],
            "stripe": stripe, "cf": cf or {}, "utm_channel": channel}


def test_never_engaged_needs_zero_opens_and_zero_clicks():
    assert A.never_engaged(row(400, 30))
    assert not A.never_engaged(row(400, 30, opened=1))
    assert not A.never_engaged(row(400, 30, clicked=1))  # image-blocking reader who clicks


def test_bucket_boundaries():
    assert A.bucket(row(365, 20), NOW) == "t2_like"
    assert A.bucket(row(364.9, 20), NOW) == "t2_young"
    assert A.bucket(row(400, 19), NOW) == "other"          # too few emails to judge
    assert A.bucket(row(100, 15), NOW) == "w2_like"
    assert A.bucket(row(100, 14), NOW) == "other"
    assert A.bucket(row(59, 15), NOW) == "other"           # too new
    assert A.bucket(row(180, 15), NOW) == "other"          # 180-365 with <20 received: neither tier
    assert A.bucket(row(500, 80, opened=3), NOW) == "other"


def test_tool_visits_skips_empty_leading_entries():
    assert A.tool_visits(row(1, 0, cf={A.TOOLS_FIELD: "|Rationality Test"})) == 1
    assert A.tool_visits(row(1, 0, cf={A.TOOLS_FIELD: "UPT|Unique Traits"})) == 2
    assert A.tool_visits(row(1, 0)) == 0


def test_sign_of_life():
    assert A.sign_of_life(row(400, 30, stripe=True))
    assert A.sign_of_life(row(400, 30, cf={A.TOOLS_FIELD: "A|B"}))
    assert A.sign_of_life(row(400, 30, cf={"Cognitive Assessment Purchase": True}))
    assert not A.sign_of_life(row(400, 30, cf={A.TOOLS_FIELD: "A", "One Helpful Idea": True}))


def test_summarize_counts_by_hand():
    rows = [
        row(400, 30),                    # t2_like
        row(400, 30, stripe=True),       # t2_like, Stripe buyer
        row(200, 25),                    # t2_young
        row(100, 15, cf={"MLA Tags (Comma-Separated)": "hive"}),  # w2_like, partner-tied
        row(400, 30, opened=5),          # other
    ]
    s = A.summarize(rows, NOW)
    assert s["rows"] == 5
    assert s["buckets"] == {"t2_like": 2, "t2_young": 1, "w2_like": 1, "other": 1}
    assert s["never_engaged"] == 4
    assert s["never_engaged_365d"] == 2
    assert s["never_engaged_180d_20plus"] == 3
    assert s["by_bucket"]["t2_like"]["stripe"] == 1
    assert s["by_bucket"]["t2_like"]["sign_of_life"] == 1
    assert s["by_bucket"]["w2_like"]["partner_tied"] == 1
    assert s["by_bucket"]["t2_like"]["received:20-39"] == 2


def _realistic(seed, plant_t2):
    """Walk-shaped rows: engaged readers plus `plant_t2` long-silent never-openers."""
    import random
    rnd = random.Random(seed)
    rows = []
    for _ in range(500):  # engaged: every one opened at least once
        received = rnd.randint(1, 120)
        rows.append(row(rnd.uniform(1, 600), received, opened=rnd.randint(1, received)))
    for _ in range(plant_t2):
        rows.append(row(rnd.uniform(365, 600), rnd.randint(20, 120), channel="import",
                        cf={"One Helpful Idea": True, "ClearerThinking.org": True}))
    rnd.shuffle(rows)
    return rows


def test_realistic_null_finds_no_candidates():
    s = A.summarize(_realistic(1, plant_t2=0), NOW)
    assert s["buckets"].get("t2_like", 0) == 0 and s["never_engaged"] == 0


def test_realistic_positive_finds_exactly_the_planted_rows():
    s = A.summarize(_realistic(2, plant_t2=137), NOW)
    assert s["buckets"]["t2_like"] == 137
    assert s["by_bucket"]["t2_like"]["sign_of_life"] == 0
