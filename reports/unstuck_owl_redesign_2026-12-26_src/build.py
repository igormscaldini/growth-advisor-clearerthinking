"""Owl stages 3 and 7 with Recraft's additions (2026-12-26), and the page that shows them.

Igor asked for two changes, made with Recraft: eggshells around the hatchling (stage 3) and a
magnifying glass, the one of the Clearer Thinking logo, in the full owl's wing (stage 7).
Stages 1, 2, 4, 5 and 6 are untouched.

How Recraft was used (its connector, personal account, Free plan):
  1. image_edit, model nano_banana_3, 7 credits each. Inputs: the current stage rendered as a
     1024px PNG on white, plus a reference (the cracking egg of stage 2 for the shells, the
     logo's magnifying glass for stage 7). The prompts asked for the addition only, with the
     owl, the flat style and the white background left as they were.
  2. vectorize_image on each result, 1 credit each -> recraft/stage3_vector.svg and
     recraft/stage7_vector.svg (their embedded metadata block removed, nothing else).

Recraft left the owl where it was, so the owl is not taken from its files: each new drawing is
the tool's own owl (base/owl-N.svg, the drawings as they were before this change), unchanged,
with only the shapes Recraft added laid over it (ADDED). That keeps the owl identical to the
other stages' drawing style and the files small. The added shapes get the set's exact colours
(the tracer's are a few units off); the magnifying glass keeps the logo's own dark grey.

    .venv/bin/python reports/unstuck_owl_redesign_2026-12-26_src/build.py

writes owl-3.svg and owl-7.svg beside this file (the ones to copy to unstuck/assets/) and the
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

DARK, BLUE, LIGHT_BLUE, CREAM, SHADOW, LOGO_DARK = "#233b47", "#0885f8", "#8fc3fb", "#f9f1e3", "#eee2cd", "#303030"
PALETTE = [DARK, BLUE, LIGHT_BLUE]
SNAP_WITHIN = 12          # a traced colour this close to a palette colour becomes that colour

# The shapes Recraft added, by their position in its vector file (the others are its copy of the owl).
ADDED = {3: range(14, 36), 7: (19, 22)}
# Colours the nearest-colour rule cannot decide. Stage 3: the tracer gave the ground shadows and
# the shell one colour; the set draws shadows in SHADOW and the egg in CREAM. Stage 7: the glass.
COLOUR = {
    3: {**{i: SHADOW for i in (15, 22, 31, 34)}, **{i: CREAM for i in (16, 20, 23, 29, 32, 35)}},
    7: {19: LOGO_DARK},
}
NOTE = {
    3: "Owl stage 3 of 7: the hatchling, with eggshells drawn with Recraft (2026-12-26).",
    7: "Owl stage 7 of 7: the full owl, with the Clearer Thinking magnifying glass drawn with Recraft (2026-12-26).",
}
NAMES = ["Egg", "Cracking", "Hatchling", "Chick", "Fledgling", "Young owl", "Full owl"]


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


def base(stage):
    """The owl as the tool drew it before this change."""
    return (HERE / "base" / f"owl-{stage}.svg").read_text().strip()


def new_drawing(stage):
    """The tool's own owl with Recraft's added shapes over it, in the set's 200 x 200 frame."""
    raw = (HERE / "recraft" / f"stage{stage}_vector.svg").read_text()
    box = [float(v) for v in re.search(r'viewBox="([^"]*)"', raw).group(1).split()]
    assert box[0] == box[1] == 0 and box[2] == box[3], box
    paths = paths_of(raw)
    added = "".join(f'<path fill="{COLOUR[stage].get(i) or nearest(paths[i][0])}" d="{paths[i][1]}"></path>'
                    for i in ADDED[stage])
    owl = base(stage)
    assert owl.startswith('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200">') and owl.endswith("</svg>")
    return (owl[:-len("</svg>")] + f'<!-- {NOTE[stage]} -->'
            f'<g transform="scale({round(200 / box[2], 6)})">{added}</g></svg>')


def page(new):
    stamp = datetime.now().strftime("%Y-%m-%d %I:%M%p").lower().replace(" 0", " ")
    live = lambda n: (ASSETS / f"owl-{n}.svg").read_text().strip() if n not in new else new[n]
    strip = "".join(
        f'<div>{live(n)}{n}. {NAMES[n - 1]}<b>{"new" if n in new else "&nbsp;"}</b></div>' for n in range(1, 8))
    what = {3: "Two halves of the shell beside the hatchling and two small shards at its feet.",
            7: "The owl holds the logo's magnifying glass (the open ring, the blue arc) in its wing."}
    pairs = "".join(f"""
    <section>
      <h2>Stage {n}: {NAMES[n - 1]}</h2>
      <p class="what">{html.escape(what[n])}</p>
      <div class="pair">
        <figure><div class="tile big">{base(n)}</div><figcaption>Now</figcaption></figure>
        <figure><div class="tile big">{new[n]}</div><figcaption>With Recraft's addition</figcaption></figure>
        <figure><div class="card"><div class="tile small">{base(n)}</div></div><figcaption>Now, at the tool's size</figcaption></figure>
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
<title>Unstuck: owl stages 3 and 7 with Recraft's additions</title>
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
  <h1>Unstuck: owl stages 3 and 7 with Recraft's additions</h1>
  <p class="sub">Made {stamp}. A preview: the tool still shows the current drawings. Stages 1, 2, 4, 5 and 6 are untouched.</p>

  <h2 style="margin-top:0">The sequence with the two new drawings</h2>
  <p class="what">Shown on the owl card's colour.</p>
  <div class="strip">{strip}</div>
  {pairs}

  <h2>The small owls of "Owls grown today"</h2>
  <p class="what">The tool reuses the stage 7 drawing at 34px for every owl grown that day, so they would carry the magnifying glass too.</p>
  <div class="shelf">Owls grown today: 3<br>{mini}</div>

  <h2>How they were made</h2>
  <ul class="notes">
    <li>Recraft edited the current drawing of each stage (image edit, then vectorize), with the cracking egg of stage 2 and the logo's magnifying glass as references. 16 credits in all.</li>
    <li>Recraft left the owl where it was, so the owl in both drawings is still the tool's own, unchanged: only the shells and the magnifying glass come from Recraft's files.</li>
    <li>The added shapes use the exact colours of the owl set. The magnifying glass keeps the logo's own dark grey.</li>
    <li>File sizes: stage 3 goes from {kb(base(3))} to {kb(new[3])}, stage 7 from {kb(base(7))} to {kb(new[7])}.</li>
  </ul>
</main>
</body>
</html>
"""
    assert "\u2014" not in text
    return text


def main():
    new = {n: new_drawing(n) for n in ADDED}
    for n, svg in new.items():
        (HERE / f"owl-{n}.svg").write_text(svg + "\n")
        print(f"owl-{n}.svg: {len(svg):,} bytes, {svg.count('<path')} shapes")
    OUT_PAGE.write_text(page(new))
    print(OUT_PAGE)


if __name__ == "__main__":
    main()
