"""Renders the seven owl stages of Unstuck to PNG: one file per stage for the review sheet (Google
Sheets cannot show an SVG) and one strip of all seven for the email to the reviewers.

    .venv/bin/python reports/unstuck_review_sheet_2026-12-26_src/review_owls.py [path of the strip]

owl/owl-N.png are committed, because the sheet loads them from this public repo. The strip goes to
data/ beside this file (ignored by git) unless a path is given. The drawings come from
unstuck/assets/owl-N.svg, the same files the tool shows.
"""
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import review_content as C  # noqa: E402

ASSETS = HERE.parents[1] / "unstuck" / "assets"
OWL_DIR = HERE / "owl"
STRIP = HERE / "data" / "owl_stages_strip.png"
STAGE_PX = 120          # CSS pixels, rendered at twice that
STRIP_WIDTH = 720


def short_when(when):
    """'After 2 finished rounds' -> '2 rounds'; 'At the start' -> 'Start'."""
    words = when.split()
    return "Start" if words[0] == "At" else f"{words[1]} {words[-1]}"


def strip_html():
    cards = "".join(
        f'<div class="card"><div class="art"><img src="{(ASSETS / f"owl-{n}.svg").as_uri()}"></div>'
        f'<b>{n}. {name}</b><span>{short_when(when)}</span></div>'
        for n, name, _caption, when, _changed in C.OWL_STAGES)
    return f"""<!doctype html><meta charset="utf-8"><style>
      body {{ margin: 0; background: #fff; font-family: Avenir, 'Avenir Next', Helvetica, Arial, sans-serif; }}
      .strip {{ width: {STRIP_WIDTH}px; box-sizing: border-box; padding: 14px 12px 12px; display: flex; gap: 8px; background: #fff; }}
      .card {{ flex: 1; text-align: center; color: #233b47; }}
      .art {{ background: #f9f1e3; border-radius: 12px; padding: 8px 4px 6px; margin-bottom: 7px; }}
      .art img {{ width: 78px; height: 78px; display: block; margin: 0 auto; }}
      b {{ display: block; font-size: 12px; line-height: 1.25; }}
      span {{ display: block; font-size: 11px; color: #6f7f87; margin-top: 2px; }}
    </style><div class="strip">{cards}</div>"""


def stage_html(n):
    return (f'<!doctype html><style>body{{margin:0;background:transparent}}img{{width:{STAGE_PX}px;height:{STAGE_PX}px;display:block}}</style>'
            f'<img src="{(ASSETS / f"owl-{n}.svg").as_uri()}">')


def main(strip_path=STRIP):
    from playwright.sync_api import sync_playwright
    OWL_DIR.mkdir(exist_ok=True)
    strip_path.parent.mkdir(parents=True, exist_ok=True)
    page_file = HERE / "data" / "_render.html"
    page_file.parent.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": STRIP_WIDTH, "height": 300}, device_scale_factor=2)
        for n in range(1, 8):
            page_file.write_text(stage_html(n))
            page.goto(page_file.as_uri())
            page.locator("img").screenshot(path=str(OWL_DIR / f"owl-{n}.png"), omit_background=True)
        page_file.write_text(strip_html())
        page.goto(page_file.as_uri())
        page.locator(".strip").screenshot(path=str(strip_path))
        browser.close()
    page_file.unlink()
    return strip_path


if __name__ == "__main__":
    out = main(Path(sys.argv[1]) if len(sys.argv) > 1 else STRIP)
    sizes = [(OWL_DIR / f"owl-{n}.png").stat().st_size for n in range(1, 8)]
    print(f"7 stage images, {sum(sizes)} bytes in all ({min(sizes)} to {max(sizes)}); strip: {out} ({out.stat().st_size} bytes)")
