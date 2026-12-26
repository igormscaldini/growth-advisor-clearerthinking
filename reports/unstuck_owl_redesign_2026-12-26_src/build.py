"""The owl drawings Igor asked to change on 2026-12-26, and the page that shows them.

His requests: stages 1 and 2, the eggs 50% smaller; stage 3, eggshells around the hatchling;
stage 7, glasses on the full owl (a first version held the logo's magnifying glass, which he did
not like). Stages 4, 5 and 6 are untouched.

Each new drawing starts from the tool's own drawing as it was before (base/owl-N.svg), whose
code is kept as it is:
  1, 2  the whole drawing at half size, standing on the same spot (the lowest point of the egg).
  3     the shapes Recraft added (shells, shards) laid over the owl.
  7     the glasses Recraft drew, laid over the owl as plain shapes.

How Recraft was used (its connector, Igor's personal account, Free plan):
  image edit of the current drawing rendered as a 1024px PNG on white (7 credits each: the shells
  and the magnifying glass with nano_banana_3, the glasses with nano_banana_2p1), then
  vectorize_image on the result (1 credit each) -> recraft/stage3_vector.svg and
  recraft/stage7_glasses_vector.svg (their embedded metadata block removed, nothing else).
  Recraft leaves the owl where it was, so the owl is never taken from its files.

Why the glasses are not its traced shapes: the tracer stacks colours, so the glasses arrive as one
dark blob covering the head's top and both lenses, with the head and the eyes painted back over
it. Laid over the tool's owl it would hide the eyes. What Recraft drew is two rings, a bridge and
two arms, so glasses() measures them in its file (circle fits) and draws exactly those, mirrored
around the owl's middle so that both sides match.

    .venv/bin/python reports/unstuck_owl_redesign_2026-12-26_src/build.py

writes owl-1, 2, 3 and 7.svg beside this file (the ones to copy to unstuck/assets/) and the
preview page reports/unstuck_owl_redesign_2026-12-26.html.
"""
import html
import re
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ASSETS = ROOT / "unstuck" / "assets"
OUT_PAGE = HERE.parent / "unstuck_owl_redesign_2026-12-26.html"

DARK, BLUE, LIGHT_BLUE, CREAM, SHADOW = "#233b47", "#0885f8", "#8fc3fb", "#f9f1e3", "#eee2cd"
PALETTE = [DARK, BLUE, LIGHT_BLUE]
SNAP_WITHIN = 12          # a traced colour this close to a palette colour becomes that colour
FRAME = 200               # every owl drawing is 200 x 200
OPEN = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {FRAME} {FRAME}">'
NAMES = ["Egg", "Cracking", "Hatchling", "Chick", "Fledgling", "Young owl", "Full owl"]

EGG_SCALE = 0.5
EGG_FOOT = (100, 178)     # the lowest point of the egg's outline: it stays where it is

# Stage 3: the shapes Recraft added, by their position in its vector file (the rest is its copy of
# the owl), and the colours the nearest-colour rule cannot decide: the tracer gave the ground
# shadows and the shell one colour, the set draws shadows in SHADOW and the egg in CREAM.
SHELLS = range(14, 36)
SHELL_COLOUR = {**{i: SHADOW for i in (15, 22, 31, 34)}, **{i: CREAM for i in (16, 20, 23, 29, 32, 35)}}

# Stage 7, positions in Recraft's vector file: the dark blob that holds the glasses, and the
# inside of the left and of the right lens.
GLASSES_BLOB, LENSES = 2, (12, 8)
FIT_WITHIN = 0.5          # a measured circle must pass this close (in drawing units) to every point


def rgb(text):
    """'rgb(5,134,250)' or '#0885f8' -> (5, 134, 250)."""
    if text.startswith("#"):
        return tuple(int(text[i:i + 2], 16) for i in (1, 3, 5))
    return tuple(int(v) for v in re.findall(r"\d+", text))


def distance(a, b):
    return sum((x - y) ** 2 for x, y in zip(rgb(a), rgb(b))) ** 0.5


def nearest(colour):
    """The palette colour within SNAP_WITHIN of a traced colour; anything else is an error."""
    best = min(PALETTE, key=lambda p: distance(p, colour))
    assert distance(best, colour) <= SNAP_WITHIN, f"no palette colour near {colour}"
    return best


def paths_of(svg_text):
    """[(fill, d)] of every <path>, in drawing order."""
    out = []
    for tag in re.findall(r"<path\b[^>]*>", svg_text):
        transform = re.search(r'transform="([^"]*)"', tag)
        assert transform is None or transform.group(1) == "translate(0,0)", tag[:80]
        out.append((re.search(r'fill="([^"]*)"', tag).group(1), re.search(r'\bd="([^"]*)"', tag).group(1)))
    return out


def traced(name):
    """Recraft's vector file: (its paths, the factor that brings its square frame to ours)."""
    raw = (HERE / "recraft" / name).read_text()
    box = [float(v) for v in re.search(r'viewBox="([^"]*)"', raw).group(1).split()]
    assert box[0] == box[1] == 0 and box[2] == box[3], box
    return paths_of(raw), FRAME / box[2]


def base(stage):
    """The drawing as the tool had it before this change."""
    return (HERE / "base" / f"owl-{stage}.svg").read_text().strip()


def inside(stage):
    """What a base drawing holds between its <svg> tags."""
    owl = base(stage)
    assert owl.startswith(OPEN) and owl.endswith("</svg>"), stage
    return owl[len(OPEN):-len("</svg>")]


def num(value):
    """A number for an SVG attribute: two decimals, no trailing zeros."""
    return f"{value:.2f}".rstrip("0").rstrip(".")


def small_egg(stage):
    """Stages 1 and 2: the whole drawing at EGG_SCALE, with EGG_FOOT left where it is."""
    x, y = (c * (1 - EGG_SCALE) for c in EGG_FOOT)
    return (f"{OPEN}<!-- Owl stage {stage} of 7: the egg at half its first size (Igor, 2026-12-26). -->"
            f'<g transform="translate({num(x)} {num(y)}) scale({num(EGG_SCALE)})">{inside(stage)}</g></svg>')


def with_shells():
    """Stage 3: the tool's own owl with the shells Recraft drew laid over it."""
    paths, k = traced("stage3_vector.svg")
    added = "".join(f'<path fill="{SHELL_COLOUR.get(i) or nearest(paths[i][0])}" d="{paths[i][1]}"></path>'
                    for i in SHELLS)
    return (f"{OPEN}{inside(3)}<!-- Owl stage 3 of 7: the hatchling, with eggshells drawn with Recraft (2026-12-26). -->"
            f'<g transform="scale({round(k, 6)})">{added}</g></svg>')


def on_curve(d):
    """The points a traced path passes through: the end of each segment, control points left out."""
    assert not re.search(r"[^MLCZz0-9.\s-]", d), "a path command this reader does not know"
    points = []
    for command, body in re.findall(r"([MLCZz])([^MLCZz]*)", d):
        numbers = [float(v) for v in re.findall(r"-?\d+\.?\d*", body)]
        pairs = list(zip(numbers[0::2], numbers[1::2]))
        points += pairs[2::3] if command == "C" else pairs
    return points


def fit_circle(points):
    """Least-squares circle through points -> (cx, cy, r, the largest distance of a point from it).

    Solves x*x + y*y + a*x + b*y + c = 0 for a, b, c (the normal equations, by elimination).
    """
    rows = [[0.0] * 4 for _ in range(3)]
    for x, y in points:
        terms, target = (x, y, 1.0), -(x * x + y * y)
        for i in range(3):
            for j in range(3):
                rows[i][j] += terms[i] * terms[j]
            rows[i][3] += terms[i] * target
    for i in range(3):
        pivot = max(range(i, 3), key=lambda r: abs(rows[r][i]))
        rows[i], rows[pivot] = rows[pivot], rows[i]
        for r in range(3):
            if r != i:
                factor = rows[r][i] / rows[i][i]
                rows[r] = [v - factor * w for v, w in zip(rows[r], rows[i])]
    a, b, c = (rows[i][3] / rows[i][i] for i in range(3))
    cx, cy = -a / 2, -b / 2
    r = (cx * cx + cy * cy - c) ** 0.5
    return cx, cy, r, max(abs(((x - cx) ** 2 + (y - cy) ** 2) ** 0.5 - r) for x, y in points)


def measured_glasses(paths, k):
    """The glasses in Recraft's file, in our units: per side (left, right) the lens centre, the
    radius of its inside and of the frame's outside, the arm's tip (x), middle (y) and thickness."""
    blob = [(x * k, y * k) for x, y in on_curve(paths[GLASSES_BLOB][1])]
    sides = []
    for index, left in zip(LENSES, (True, False)):
        cx, cy, r_in, off = fit_circle([(x * k, y * k) for x, y in on_curve(paths[index][1])])
        assert off <= FIT_WITHIN, ("lens", index, off)
        # The frame's outside shows in the blob's outline only under the lens (above it the blob
        # runs on into the head), on this lens's side of the middle.
        under = [(x, y) for x, y in blob if (x < FRAME / 2) == left and y > cy + 0.4 * r_in]
        _, _, r_out, off = fit_circle(under)
        assert off <= FIT_WITHIN and len(under) >= 6, ("frame", index, off, len(under))
        beyond = [(x, y) for x, y in blob if (cx - x if left else x - cx) > r_out + 1]   # the arm
        ys = [y for _, y in beyond]
        tip = min(x for x, _ in beyond) if left else max(x for x, _ in beyond)
        sides.append({"cx": cx, "cy": cy, "r_in": r_in, "r_out": r_out,
                      "tip": tip, "bar_y": (min(ys) + max(ys)) / 2, "bar": max(ys) - min(ys)})
    return sides


def glasses():
    """What to draw: Recraft's glasses mirrored around the owl's middle (both sides averaged).

    apart = from the owl's middle to a lens centre, ring = the frame's middle line, frame = its
    thickness, reach = from the owl's middle to an arm's tip, bar = thickness of arms and bridge.
    """
    left, right = measured_glasses(*traced("stage7_glasses_vector.svg"))
    mean = lambda key: (left[key] + right[key]) / 2
    assert abs(mean("cx") - FRAME / 2) < 0.5, "the glasses are not centred on the owl"
    r_in, r_out = mean("r_in"), mean("r_out")
    return {"apart": (right["cx"] - left["cx"]) / 2, "y": mean("cy"), "ring": (r_in + r_out) / 2,
            "frame": r_out - r_in, "reach": ((FRAME / 2 - left["tip"]) + (right["tip"] - FRAME / 2)) / 2,
            "bar_y": mean("bar_y"), "bar": mean("bar")}


def with_glasses():
    """Stage 7: the tool's own owl wearing the glasses Recraft drew."""
    g, mid = glasses(), FRAME / 2
    ring_edge = g["apart"] + g["ring"] + g["frame"] / 2 - 1        # an arm starts just inside the frame
    cap = g["reach"] - g["bar"] / 2                                # the round end reaches the tip
    lenses = "".join(f'<circle cx="{num(mid + side * g["apart"])}" cy="{num(g["y"])}" r="{num(g["ring"])}"'
                     f' stroke-width="{num(g["frame"])}"></circle>' for side in (-1, 1))
    arms = " ".join(f'M{num(mid + side * cap)} {num(g["bar_y"])} H{num(mid + side * ring_edge)}' for side in (-1, 1))
    bridge = f'M{num(mid - g["apart"] + g["ring"])} {num(g["bar_y"])} H{num(mid + g["apart"] - g["ring"])}'
    return (f"{OPEN}{inside(7)}<!-- Owl stage 7 of 7: the full owl, with the glasses drawn with Recraft (2026-12-26). -->"
            f'<g fill="none" stroke="{DARK}">{lenses}'
            f'<path d="{bridge}" stroke-width="{num(g["bar"])}"></path>'
            f'<path d="{arms}" stroke-width="{num(g["bar"])}" stroke-linecap="round"></path></g></svg>')


def new_drawings():
    return {1: small_egg(1), 2: small_egg(2), 3: with_shells(), 7: with_glasses()}


def page(new):
    stamp = datetime.now().strftime("%Y-%m-%d %I:%M%p").lower().replace(" 0", " ")
    shown = lambda n: new[n] if n in new else (ASSETS / f"owl-{n}.svg").read_text().strip()
    strip = "".join(
        f'<div>{shown(n)}{n}. {NAMES[n - 1]}<b>{"new" if n in new else "&nbsp;"}</b></div>' for n in range(1, 8))
    what = {1: "The egg at half its size, standing on the same spot.",
            2: "The cracking egg at half its size, standing on the same spot.",
            3: "Two halves of the shell beside the hatchling and two small shards at its feet.",
            7: "The owl wears round glasses."}
    pairs = "".join(f"""
    <section>
      <h2>Stage {n}: {NAMES[n - 1]}</h2>
      <p class="what">{html.escape(what[n])}</p>
      <div class="pair">
        <figure><div class="tile big">{base(n)}</div><figcaption>Before</figcaption></figure>
        <figure><div class="tile big">{new[n]}</div><figcaption>New</figcaption></figure>
        <figure><div class="card"><div class="tile small">{base(n)}</div></div><figcaption>Before, at the tool's size</figcaption></figure>
        <figure><div class="card"><div class="tile small">{new[n]}</div></div><figcaption>New, at the tool's size</figcaption></figure>
      </div>
    </section>""" for n in sorted(new))
    mini = "".join(f'<span class="mini">{new[7]}</span>' for _ in range(3))
    kb = lambda text: f"{len(text.encode()) / 1000:.1f} KB"
    text = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Unstuck: the new owl drawings</title>
<style>
  body {{ margin: 0; background: #fff; color: {DARK}; font-family: Avenir, "Avenir Next", Inter, -apple-system, "Segoe UI", sans-serif; }}
  main {{ max-width: 1180px; margin: 0 auto; padding: 44px 28px 64px; }}
  h1 {{ font-size: 30px; margin: 0 0 6px; }}
  .sub {{ color: #6b7a83; font-size: 15px; margin: 0 0 30px; }}
  h2 {{ font-size: 20px; margin: 44px 0 4px; }}
  .what {{ font-size: 15px; color: #4a5a63; margin: 0 0 16px; }}
  .strip {{ display: flex; align-items: flex-end; gap: 6px; background: {CREAM}; border-radius: 18px; padding: 22px 18px 14px; overflow-x: auto; }}
  .strip div {{ flex: 1 0 118px; text-align: center; font-size: 13px; color: #6b7a83; }}
  .strip svg {{ width: 118px; height: 118px; display: block; margin: 0 auto 6px; }}
  .strip b {{ display: block; color: {BLUE}; font-size: 11px; letter-spacing: .08em; text-transform: uppercase; margin-top: 2px; }}
  .pair {{ display: flex; flex-wrap: wrap; align-items: flex-end; gap: 20px; }}
  figure {{ margin: 0; }}
  figcaption {{ font-size: 13px; color: #6b7a83; margin-top: 8px; text-align: center; }}
  .tile {{ background: {CREAM}; border-radius: 18px; }}
  .tile svg {{ display: block; }}
  .big svg {{ width: 290px; height: 290px; }}
  .card {{ background: {CREAM}; border-radius: 18px; padding: 20px 40px 16px; }}
  .small svg {{ width: 150px; height: 150px; }}
  .shelf {{ background: {CREAM}; border-radius: 18px; padding: 14px 20px; display: inline-block; font-size: 15px; }}
  .mini svg {{ width: 34px; height: 34px; vertical-align: middle; margin: 0 1px; }}
  .notes {{ font-size: 15px; line-height: 1.55; max-width: 780px; padding-left: 20px; }}
  .notes li {{ margin-bottom: 8px; }}
</style>
</head>
<body>
<main>
  <h1>Unstuck: the new owl drawings</h1>
  <p class="sub">Made {stamp}. Stages 1, 2, 3 and 7 changed; stages 4, 5 and 6 are untouched.</p>

  <h2 style="margin-top:0">The sequence with the new drawings</h2>
  <p class="what">Shown on the owl card's colour.</p>
  <div class="strip">{strip}</div>
  {pairs}

  <h2>The small owls of "Owls grown today"</h2>
  <p class="what">The tool reuses the stage 7 drawing at 34px for every owl grown that day, so they wear the glasses too.</p>
  <div class="shelf">Owls grown today: 3<br>{mini}</div>

  <h2>How they were made</h2>
  <ul class="notes">
    <li>Eggs: the same drawings at half size, the bottom of the egg kept where it was, so the egg rests on the same ground as the owls that follow.</li>
    <li>Shells and glasses: Recraft edited the current drawing of each stage (image edit, then vectorize). It left the owl where it was, so the owl in both drawings is still the tool's own, unchanged.</li>
    <li>The shells are Recraft's traced shapes in the colours of the owl set. The glasses are the two rings, bridge and arms Recraft drew, redrawn as plain shapes at the size and place it gave them, mirrored so both sides match (its traced file fuses them with the head and the eyes).</li>
    <li>File sizes: stage 3 goes from {kb(base(3))} to {kb(new[3])}, stage 7 from {kb(base(7))} to {kb(new[7])}; the eggs stay under 1 KB.</li>
  </ul>
</main>
</body>
</html>
"""
    assert "\u2014" not in text
    return text


def main():
    new = new_drawings()
    for n, svg in new.items():
        (HERE / f"owl-{n}.svg").write_text(svg + "\n")
        print(f"owl-{n}.svg: {len(svg):,} bytes")
    print("glasses:", {key: round(value, 2) for key, value in glasses().items()})
    OUT_PAGE.write_text(page(new))
    print(OUT_PAGE)


if __name__ == "__main__":
    main()
