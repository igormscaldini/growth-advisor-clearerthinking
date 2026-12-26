"""The owl drawings changed on 2026-12-26 (half-size eggs, eggshells, glasses): the builder in
reports/unstuck_owl_redesign_2026-12-26_src/ and the four drawings it writes."""
import importlib.util
import math
import random
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "reports" / "unstuck_owl_redesign_2026-12-26_src"
spec = importlib.util.spec_from_file_location("owl_redesign_build", SRC / "build.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)

CHANGED = (1, 2, 3, 7)


def circle_points(cx, cy, r, count=12, start=0.0, sweep=2 * math.pi):
    return [(cx + r * math.cos(start + sweep * i / count), cy + r * math.sin(start + sweep * i / count))
            for i in range(count)]


# ---- colours and paths ----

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
        build.nearest("rgb(245,236,219)")                    # the shell and shadow tone: decided by SHELL_COLOUR


def test_paths_of_keeps_the_drawing_order():
    svg = ('<svg viewBox="0 0 10 10"><path d="M0 0 L1 1 Z" fill="rgb(1,2,3)" transform="translate(0,0)"></path>'
           '<path fill="rgb(4,5,6)" d="M2 2 L3 3 Z"></path></svg>')
    assert build.paths_of(svg) == [("rgb(1,2,3)", "M0 0 L1 1 Z"), ("rgb(4,5,6)", "M2 2 L3 3 Z")]


def test_paths_of_refuses_a_moved_path():
    with pytest.raises(AssertionError):
        build.paths_of('<svg><path d="M0 0" fill="rgb(1,2,3)" transform="translate(5,0)"></path></svg>')


def test_num_drops_trailing_zeros():
    assert [build.num(v) for v in (0.5, 50, 22.4666, 99.6)] == ["0.5", "50", "22.47", "99.6"]


# ---- the measuring behind the glasses ----

def test_on_curve_keeps_end_points_and_drops_control_points():
    d = "M 1 2 C 9 9 8 8 3 4 C 7 7 6 6 5 6 L 7 8 z"
    assert build.on_curve(d) == [(1.0, 2.0), (3.0, 4.0), (5.0, 6.0), (7.0, 8.0)]


def test_on_curve_refuses_commands_it_does_not_read():
    with pytest.raises(AssertionError):
        build.on_curve("M 0 0 Q 1 1 2 2")


def test_fit_circle_on_four_points_worked_by_hand():
    # (15,20), (5,20), (10,25), (10,15) all sit 5 from (10, 20)
    cx, cy, r, off = build.fit_circle([(15, 20), (5, 20), (10, 25), (10, 15)])
    assert (cx, cy, r) == pytest.approx((10, 20, 5)) and off == pytest.approx(0, abs=1e-9)


def test_fit_circle_from_an_arc_only():
    # the lower third of a circle, as the frames show under a lens: centre (72, 100), radius 25
    cx, cy, r, off = build.fit_circle(circle_points(72, 100, 25, count=9, start=0.4, sweep=2.2))
    assert (cx, cy, r) == pytest.approx((72, 100, 25), abs=1e-6) and off < 1e-6


def test_fit_circle_reports_how_far_the_points_stray():
    # a square is no circle: its corners sit on one, the middles of its sides do not
    square = [(0, 0), (10, 0), (10, 10), (0, 10), (5, 0), (10, 5), (5, 10), (0, 5)]
    cx, cy, r, off = build.fit_circle(square)
    assert (cx, cy) == pytest.approx((5, 5)) and off > 0.5


def test_fit_circle_with_noise_stays_close():
    rng = random.Random(7)
    noisy = [(x + rng.uniform(-0.2, 0.2), y + rng.uniform(-0.2, 0.2)) for x, y in circle_points(127, 99, 20, count=40)]
    cx, cy, r, off = build.fit_circle(noisy)
    assert abs(cx - 127) < 0.15 and abs(cy - 99) < 0.15 and abs(r - 20) < 0.15 and off < 0.5


def synthetic_glasses(left=(70, 100, 20, 25), right=(130, 100, 20, 25), tips=(40, 160), bar=4):
    """Paths laid out like Recraft's file (positions GLASSES_BLOB and LENSES), in a frame of 2000."""
    k = 10.0
    def d_of(points):
        return "M " + " L ".join(f"{x * k} {y * k}" for x, y in points) + " z"
    blob = []
    for (cx, cy, _, r_out), tip in zip((left, right), tips):
        blob += circle_points(cx, cy, r_out, count=10, start=0.5, sweep=2.1)     # the frame under the lens
        blob += [(tip, cy - bar / 2), (tip, cy + bar / 2)]                        # the arm's end
    paths = [("rgb(0,0,0)", "M 0 0 z")] * 13
    paths[build.GLASSES_BLOB] = ("rgb(35,61,74)", d_of(blob))
    for index, (cx, cy, r_in, _) in zip(build.LENSES, (left, right)):
        paths[index] = ("rgb(255,255,255)", d_of(circle_points(cx, cy, r_in)))
    return paths, 1 / k


def test_measured_glasses_recovers_what_was_drawn():
    left, right = build.measured_glasses(*synthetic_glasses())
    assert (left["cx"], left["cy"], left["r_in"], left["r_out"]) == pytest.approx((70, 100, 20, 25), abs=1e-6)
    assert (right["cx"], right["cy"], right["r_in"], right["r_out"]) == pytest.approx((130, 100, 20, 25), abs=1e-6)
    assert (left["tip"], right["tip"]) == pytest.approx((40, 160))
    assert (left["bar"], left["bar_y"]) == pytest.approx((4, 100))


def test_measured_glasses_keeps_the_two_sides_apart():
    # a left lens that is bigger than the right one must come back bigger, not averaged here
    left, right = build.measured_glasses(*synthetic_glasses(left=(68, 101, 22, 26), right=(130, 99, 19, 24)))
    assert (left["r_in"], left["r_out"], left["cy"]) == pytest.approx((22, 26, 101), abs=1e-6)
    assert (right["r_in"], right["r_out"], right["cy"]) == pytest.approx((19, 24, 99), abs=1e-6)


def test_the_glasses_follow_what_recraft_drew():
    paths, k = build.traced("stage7_glasses_vector.svg")
    left, right = build.measured_glasses(paths, k)
    g = build.glasses()
    # the mirrored version stays within half a unit of each side as drawn (the frame is 200 wide)
    for side, sign in ((left, -1), (right, 1)):
        assert abs((100 + sign * g["apart"]) - side["cx"]) < 0.5 and abs(g["y"] - side["cy"]) < 0.5
        assert abs((g["ring"] - g["frame"] / 2) - side["r_in"]) < 0.5
        assert abs((g["ring"] + g["frame"] / 2) - side["r_out"]) < 0.5
        assert abs((100 + sign * g["reach"]) - side["tip"]) < 0.5
    # an independent reading of each lens: the box around ALL its numbers, control points included,
    # holds the circle and is at most a few units wider than it
    for index, side in zip(build.LENSES, (left, right)):
        numbers = [float(v) * k for v in re.findall(r"-?\d+\.?\d*", paths[index][1])]
        xs, ys = numbers[0::2], numbers[1::2]
        assert min(xs) - 0.5 <= side["cx"] - side["r_in"] and side["cx"] + side["r_in"] <= max(xs) + 0.5
        assert abs((min(ys) + max(ys)) / 2 - side["cy"]) < 1.5 and abs((max(ys) - min(ys)) / 2 - side["r_in"]) < 1.5


def test_the_glasses_sit_on_the_eyes_and_inside_the_frame():
    g = build.glasses()
    # the owl's eyes are white discs at x 80 and 120, y 98, radius 19 (base drawing): each pupil
    # (x 82 and 122, radius 9) must show whole inside its lens
    inner = g["ring"] - g["frame"] / 2
    for pupil_x, lens_x in ((82, 100 - g["apart"]), (122, 100 + g["apart"])):
        assert math.hypot(pupil_x - lens_x, 100 - g["y"]) + 9 < inner
    assert 100 - g["reach"] > 0 and 100 + g["reach"] < 200
    assert 3 < g["frame"] < 6 and 3 < g["bar"] < 6


# ---- the drawings ----

@pytest.mark.parametrize("stage", CHANGED)
def test_a_new_drawing_keeps_the_old_code_and_the_frame(stage):
    new = build.new_drawings()[stage]
    assert build.inside(stage) in new, "the drawing's own code must be untouched"
    assert new.startswith(build.OPEN) and new.endswith("</svg>") and new.count("<svg") == 1
    assert not re.search(r"<script|href|<image|<metadata|\son\w+=", new)
    assert "#ffffff" not in new.replace(build.inside(stage), "") and "rgb(" not in new


@pytest.mark.parametrize("stage", [1, 2])
def test_the_egg_is_half_size_and_stands_on_the_same_spot(stage):
    new = build.new_drawings()[stage]
    tx, ty, scale = (float(v) for v in re.search(r'<g transform="translate\(([\d.]+) ([\d.]+)\) scale\(([\d.]+)\)">', new).groups())
    assert scale == 0.5
    # the egg's outline in the base drawing runs from y 40 to y 178 around x 100
    assert "M100 40 C" in build.base(stage) and "100 178 C" in build.base(stage)
    foot_x, foot_y = 100 * scale + tx, 178 * scale + ty
    top_y = 40 * scale + ty
    assert (foot_x, foot_y) == (100, 178)                    # worked by hand: 50 + 50, 89 + 89
    assert foot_y - top_y == (178 - 40) / 2                  # half as tall: 69


def test_the_shells_are_only_added_shapes_in_the_set_colours():
    new = build.new_drawings()[3]
    extra = new[new.index("<g transform"):]
    assert extra.count("<path") == len(build.SHELLS)
    assert set(re.findall(r'fill="([^"]*)"', extra)) <= {build.DARK, build.BLUE, build.LIGHT_BLUE, build.CREAM, build.SHADOW}
    paths, k = build.traced("stage3_vector.svg")
    for i in build.SHELLS:
        numbers = [float(v) * k for v in re.findall(r"-?\d+\.?\d*", paths[i][1])]
        assert min(numbers) >= 0 and max(numbers) <= 200, i


def test_the_glasses_are_two_rings_a_bridge_and_two_arms():
    new = build.new_drawings()[7]
    extra = new[new.index("<!-- Owl stage 7"):]
    assert extra.count("<circle") == 2 and extra.count("<path") == 2
    assert set(re.findall(r'(?:fill|stroke)="([^"]*)"', extra)) == {"none", build.DARK}
    (x1, r1), (x2, r2) = [(float(a), float(b)) for a, b in re.findall(r'<circle cx="([\d.]+)" cy="[\d.]+" r="([\d.]+)"', extra)]
    assert r1 == r2 and x1 + x2 == pytest.approx(200)        # mirrored around the owl's middle


@pytest.mark.parametrize("stage", CHANGED)
def test_the_saved_drawings_are_what_the_builder_writes(stage):
    assert (SRC / f"owl-{stage}.svg").read_text() == build.new_drawings()[stage] + "\n"


def test_the_tool_shows_the_new_drawings():
    # once published, unstuck/assets holds exactly the builder's files (edit build.py, not the copies)
    for stage in CHANGED:
        assert (ROOT / "unstuck" / "assets" / f"owl-{stage}.svg").read_text() == (SRC / f"owl-{stage}.svg").read_text()
