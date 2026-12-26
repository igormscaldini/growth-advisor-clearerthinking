"""The thumbnail study (reports/youtube_thumbnail_patterns_2026-12-26_src): its counts and its page."""
import importlib.util
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "reports" / "youtube_thumbnail_patterns_2026-12-26_src"
spec = importlib.util.spec_from_file_location("youtube_thumbnail_patterns_build", SRC / "build_report.py")
br = importlib.util.module_from_spec(spec)
spec.loader.exec_module(br)


def row(channel, label, words, who, bg, ptr=0, emph=0, cmp=0, hand=0):
    return {"channel": channel, "label": label, "words": str(words), "who": who, "bg": bg,
            "ptr": str(ptr), "emph": str(emph), "cmp": str(cmp), "hand": str(hand), "text": ""}


def test_tally_on_four_thumbnails_worked_by_hand():
    rows = [row("a", "R1", 0, "F", "D", ptr=1, hand=1), row("a", "R2", 2, "P", "B", emph=1),
            row("a", "R3", 3, "C", "S"), row("a", "T1", 7, "N", "D", ptr=1)]
    t = br.tally(rows)
    assert (t["n"], t["notext"], t["text"], t["le3"]) == (4, 1, 3, 2)
    assert t["med_text"] == 3 and t["max_words"] == 7  # words present: 2, 3, 7
    assert (t["real"], t["char"], t["nobody"]) == (2, 1, 1)
    assert (t["D"], t["B"], t["S"], t["simple"]) == (2, 1, 1, 3)
    assert (t["ptr"], t["emph"], t["cmp"], t["hand"]) == (2, 1, 0, 1)


def test_tally_when_no_thumbnail_has_words():
    t = br.tally([row("a", "R1", 0, "N", "D"), row("a", "R2", 0, "N", "S")])
    assert (t["notext"], t["text"], t["le3"], t["med_text"]) == (2, 0, 0, 0)


def test_tally_median_of_an_even_count_is_the_midpoint():
    t = br.tally([row("a", "R1", 6, "C", "B"), row("a", "R2", 7, "C", "B")])
    assert t["med_text"] == 6.5 and br.num(t["med_text"]) == "6.5" and br.num(3.0) == "3"


def test_tally_refuses_an_unknown_category():
    with pytest.raises(AssertionError):
        br.tally([row("a", "R1", 1, "X", "D")])


def test_pct_rounds_to_whole_percent():
    assert (br.pct(1, 3), br.pct(2, 3), br.pct(66, 224)) == (33, 67, 29)


def synthetic():
    """Two reference channels (one prints its title on the image), Spencer's channel and the wide Veritasium set."""
    groups = [{"group": "g", "channels": [{"key": "plain", "name": "Plain", "fixed": "x"},
                                           {"key": "TEDEd", "name": "TED-Ed", "fixed": "y"}]}]
    codes = [row("plain", "R1", 0, "N", "D"), row("plain", "R2", 2, "F", "S", ptr=1), row("plain", "T1", 3, "N", "B"),
             row("TEDEd", "R1", 8, "C", "B"), row("TEDEd", "T1", 4, "C", "B", emph=1),
             row(br.CT, "R1", 5, "N", "B"), row(br.WIDE, "1", 1, "N", "D")]
    video = lambda label, day, kind="recent": {"label": label, "id": "id" + label, "set": kind, "uploaded": day, "views": 1}
    sample = {"plain": [video("R1", "20260101"), video("R2", "20260102"), video("T1", "20200101", "top")],
              "TEDEd": [video("R1", "20260101"), video("T1", "20200101", "top")],
              br.CT: [video("R1", "20260920")], br.WIDE: [video("1", "20250815")]}
    return sample, codes, groups


def test_numbers_count_only_the_reference_channels():
    n, by = br.numbers(*synthetic())
    assert (n["ref_n"], n["ref_channels"]) == (5, 2)  # Spencer's and the wide set are left out
    assert (n["notext_n"], n["notext_pct"]) == (1, 20)
    assert (n["text_n"], n["le3_n"], n["le3_of_text_pct"]) == (4, 2, 50)  # words 2, 3, 8, 4
    assert n["med_words"] == "3.5"
    assert (n["nt_text_n"], n["nt_le3_n"], n["nt_le3_pct"]) == (2, 2, 100)  # without the title-on-image channel
    assert (n["S_n"], n["scene_sed_rober"]) == (1, 0)
    assert n["c.plain.ptr"] == 1 and n["rt.plain.n.R"] == 2 and n["rt.plain.n.T"] == 1
    assert (n["wide_from"], n["ct_from"], n["ct_to"]) == ("2025-08", "2026-09-20", "2026-09-20")
    assert set(by) == {"plain", "TEDEd", br.CT, br.WIDE}


def test_strip_links_each_thumbnail_to_its_video():
    sample, _, _ = synthetic()
    out = br.strip_html("plain:R1,T1; TEDEd:R1 | A caption | years", sample, {"plain": "Plain", "TEDEd": "TED-Ed"})
    assert out.count("<a ") == 3 and out.count("mqdefault.jpg") == 3
    assert "watch?v=idT1" in out and "Plain, 2020" in out and '<p class="cap">A caption</p>' in out
    assert br.strip_html("plain:* | | bare grid8", sample, {}).count("<a ") == 3


def test_real_sources_are_complete():
    sample, codes, groups = br.load()  # asserts that every sampled thumbnail is coded exactly once
    n, by = br.numbers(sample, codes, groups)
    assert (n["ref_channels"], n["ref_n"]) == (14, 224)
    assert all(len(by[c["key"]]) == 16 for g in groups for c in g["channels"]) and len(by[br.CT]) == 16
    assert all(len(v["id"]) == 11 for videos in sample.values() for v in videos)


def test_page_builds_with_every_number_and_thumbnail_filled_in(tmp_path, monkeypatch):
    monkeypatch.setattr(br, "OUT", tmp_path / "page.html")
    page = br.build().read_text()
    assert "<<" not in page and "[[" not in page and "\u2014" not in page
    assert page.count('class="score') >= 13 and page.count("<img ") > 300
