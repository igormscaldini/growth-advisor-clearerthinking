"""Owl stages 3 and 7 with Recraft's additions: the builder in
reports/unstuck_owl_redesign_2026-12-26_src/ and the two drawings it writes."""
import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "reports" / "unstuck_owl_redesign_2026-12-26_src"
spec = importlib.util.spec_from_file_location("owl_redesign_build", SRC / "build.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


def test_rgb_reads_both_notations():
    assert build.rgb("rgb(5,134,250)") == (5, 134, 250)
    assert build.rgb("#0885f8") == (8, 133, 248)


def test_distance_worked_by_hand():
    # (3, 4, 0) apart -> 5
    assert build.distance("rgb(10,10,10)", "rgb(13,14,10)") == 5


def test_a_traced_colour_becomes_the_set_colour_it_is_close_to():
    assert build.nearest("rgb(5,134,250)") == "#0885f8"      # the tracer's blue, 3.7 away
    assert build.nearest("rgb(142,194,250)") == "#8fc3fb"    # its light blue
    assert build.nearest("rgb(34,59,73)") == "#233b47"       # its dark


def test_a_colour_far_from_the_palette_is_an_error_not_a_guess():
    with pytest.raises(AssertionError):
        build.nearest("rgb(245,236,219)")                    # the shell and shadow tone: decided by COLOUR


def test_paths_of_keeps_the_drawing_order():
    svg = ('<svg viewBox="0 0 10 10"><path d="M0 0 L1 1 Z" fill="rgb(1,2,3)" transform="translate(0,0)"></path>'
           '<path fill="rgb(4,5,6)" d="M2 2 L3 3 Z"></path></svg>')
    assert build.paths_of(svg) == [("rgb(1,2,3)", "M0 0 L1 1 Z"), ("rgb(4,5,6)", "M2 2 L3 3 Z")]


def test_paths_of_refuses_a_moved_path():
    with pytest.raises(AssertionError):
        build.paths_of('<svg><path d="M0 0" fill="rgb(1,2,3)" transform="translate(5,0)"></path></svg>')


@pytest.mark.parametrize("stage", [3, 7])
def test_the_new_drawing_is_the_old_owl_plus_only_the_added_shapes(stage):
    old, new = build.base(stage), build.new_drawing(stage)
    assert new.startswith(old[:-len("</svg>")]), "the owl's own code must be untouched"
    extra = new[len(old) - len("</svg>"):]
    assert extra.count("<path") == len(build.ADDED[stage])
    assert 'viewBox="0 0 200 200"' in new and new.count("<svg") == 1
    assert not re.search(r"<script|href|<image|<metadata|\son\w+=", new)
    # no white sheet behind the drawing: the card's colour has to show
    assert "#ffffff" not in extra and "rgb(255,255,255)" not in extra
    # every added shape uses a colour of the set or the logo's dark
    allowed = {build.DARK, build.BLUE, build.LIGHT_BLUE, build.CREAM, build.SHADOW, build.LOGO_DARK}
    assert set(re.findall(r'fill="([^"]*)"', extra)) <= allowed


def test_the_added_shapes_sit_inside_the_frame():
    for stage in (3, 7):
        raw = (SRC / "recraft" / f"stage{stage}_vector.svg").read_text()
        size = float(re.search(r'viewBox="0 0 (\d+)', raw).group(1))
        paths = build.paths_of(raw)
        for i in build.ADDED[stage]:
            numbers = [float(v) for v in re.findall(r"-?\d+\.?\d*", paths[i][1])]
            assert min(numbers) >= 0 and max(numbers) <= size, (stage, i)


def test_the_magnifying_glass_keeps_the_logo_colours():
    new = build.new_drawing(7)
    extra = new[new.index("<g transform"):]
    assert re.findall(r'fill="([^"]*)"', extra) == [build.LOGO_DARK, build.BLUE]
    assert build.LOGO_DARK.lstrip("#") in (ROOT / "unstuck" / "assets" / "ct-logo.svg").read_text().lower()


@pytest.mark.parametrize("stage", [3, 7])
def test_the_saved_drawings_are_what_the_builder_writes(stage):
    assert (SRC / f"owl-{stage}.svg").read_text() == build.new_drawing(stage) + "\n"
