"""check_union.py: is a combined segment exactly its parts? Hand-worked sets (no network)."""
import importlib.util
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "reports" / "beehiiv_cleanup_2026-12-11_src"
spec = importlib.util.spec_from_file_location("cleanup_check_union", SRC / "check_union.py")
cu = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cu)


def test_exact_union_of_two_separate_parts():
    got = cu.compare({1, 2, 3, 4, 5}, {"A": {1, 2}, "B": {3, 4, 5}})
    assert got == {"combined": 5, "parts": {"A": 2, "B": 3}, "parts_together": 5, "overlap_between_parts": 0,
                   "missing_from_combined": 0, "extra_in_combined": 0, "exact": True}


def test_same_size_is_not_enough():
    # Five people on both sides, but 5 is missing and 9 does not belong: the counts agree, the people do not.
    got = cu.compare({1, 2, 3, 4, 9}, {"A": {1, 2}, "B": {3, 4, 5}})
    assert got["combined"] == got["parts_together"] == 5
    assert (got["missing_from_combined"], got["extra_in_combined"], got["exact"]) == (1, 1, False)


def test_parts_that_share_people_are_reported():
    # A and B share person 2: four different people in all, one counted in both parts.
    got = cu.compare({1, 2, 3, 4}, {"A": {1, 2}, "B": {2, 3, 4}})
    assert got["parts_together"] == 4 and got["overlap_between_parts"] == 1 and got["exact"] is True


def test_missing_only_and_extra_only():
    assert cu.compare({1, 2}, {"A": {1, 2}, "B": {3}})["missing_from_combined"] == 1
    assert cu.compare({1, 2, 3, 7, 8}, {"A": {1, 2}, "B": {3}})["extra_in_combined"] == 2


def test_empty_segments():
    got = cu.compare(set(), {"A": set(), "B": set()})
    assert got["exact"] is True and got["combined"] == 0 and got["overlap_between_parts"] == 0


def test_locate_counts_where_another_segment_sits():
    combined, parts = {1, 2, 3, 4, 5}, {"A": {1, 2}, "B": {3, 4, 5}}
    # Of the four people 2, 4, 5 and 6: three are in the combined segment (2 in A; 4 and 5 in B), 6 is outside.
    assert cu.locate({2, 4, 5, 6}, combined, parts) == {"members": 4, "in_combined": 3, "in_parts": {"A": 1, "B": 2}}
    assert cu.locate(set(), combined, parts) == {"members": 0, "in_combined": 0, "in_parts": {"A": 0, "B": 0}}
