"""RETIRED 2026-11-30: the owl stages and the cause icons are now the original prototype's
drawings (copied from igormscaldini.github.io/unstuck-prototype, see unstuck/assets/), so this
script must NOT be run (it would overwrite owl-1..7.svg with the Recraft set). Kept as history.

Split the two Recraft sheets in unstuck/assets/src into one SVG per item.

owl-sequence.svg (7 stages in a row) -> owl-1.svg .. owl-7.svg, each in its own tight box;
the cards show them at growing heights (OWL_HEIGHTS in unstuck/index.html, .uo.sN in the GT owl).
cause-icons.svg (2 columns x 3 rows) is NOT used any more: since 2026-11-30 (Igor) the cause
icons are the line icons of the original prototype (cause-<key>.svg, hand-kept), so
split_icons() is not called. Running this script only rewrites owl-1..7.svg.
Each output keeps the whole drawing and only changes the root viewBox (crops are cheap and
exact). Rerun after regenerating a sheet: python unstuck/assets/split_sheets.py
"""
import io, re, sys
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
SRC = HERE / "src"
W = 2400  # render width in px

def render(svg_path):
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        pg = b.new_page(viewport={"width": W, "height": 100})
        svg = svg_path.read_text()
        vb = [float(x) for x in re.search(r'viewBox="([^"]+)"', svg).group(1).split()]
        h = int(W * vb[3] / vb[2])
        pg.set_viewport_size({"width": W, "height": h})
        inline = re.sub(r'\s(width|height|preserveAspectRatio)="[^"]*"', "", svg, count=3)
        pg.set_content(f'<html><body style="margin:0;background:#fff">{inline}</body></html>')
        pg.wait_for_timeout(300)
        png = pg.screenshot(clip={"x": 0, "y": 0, "width": W, "height": h})
        b.close()
    return Image.open(io.BytesIO(png)).convert("RGB"), vb

def ink_mask(img):
    px = img.load(); w, h = img.size
    return [[(min(px[x, y]) < 240) for x in range(w)] for y in range(h)]

def runs(profile, min_gap):
    """Runs of True in a 1-D profile, merging runs separated by gaps shorter than min_gap."""
    out, start = [], None
    for i, v in enumerate(profile + [False]):
        if v and start is None: start = i
        if not v and start is not None:
            out.append([start, i - 1]); start = None
    merged = []
    for r in out:
        if merged and r[0] - merged[-1][1] < min_gap: merged[-1][1] = r[1]
        else: merged.append(r)
    return merged

def merge_to(rs, n):
    rs = [list(r) for r in rs]
    while len(rs) > n:
        gaps = [rs[i + 1][0] - rs[i][1] for i in range(len(rs) - 1)]
        i = gaps.index(min(gaps)); rs[i][1] = rs[i + 1][1]; del rs[i + 1]
    return rs

def write_crop(svg_text, vb, box_px, scale, out, name):
    x0, y0, x1, y1 = box_px
    bx, by, bw, bh = x0 * scale, y0 * scale, (x1 - x0) * scale, (y1 - y0) * scale
    s = re.sub(r'viewBox="[^"]+"', f'viewBox="{bx:.1f} {by:.1f} {bw:.1f} {bh:.1f}"', svg_text, count=1)
    s = re.sub(r'\s(width|height|preserveAspectRatio|style)="[^"]*"', "", s, count=4)
    # Recraft adds a 4 KB c2pa manifest and a white path over the whole canvas: drop both,
    # the crops must sit on any background (the cream owl card, the blue card hover).
    s = re.sub(r"<metadata>.*?</metadata>", "", s, flags=re.S)
    s = re.sub(r'<path transform="translate\(0,0\)" fill="rgb\(25\d,25\d,25\d\)" d="M 0 0 L [\d.]+ 0 L [\d.]+ [\d.]+ L 0 [\d.]+ L 0 0 z"/>\s*', "", s, count=1)
    assert "<metadata>" not in s and 'd="M 0 0 L' not in s, "background or metadata survived"
    # Keep only the paths that touch the box (the sheet's paths use absolute coordinates, so
    # the numbers in d give a bounding box); otherwise every crop carries the whole sheet.
    def inside(m):
        nums = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", m.group(1))]
        xs, ys = nums[0::2], nums[1::2]
        if not xs or not ys: return m.group(0)
        hit = max(xs) >= bx and min(xs) <= bx + bw and max(ys) >= by and min(ys) <= by + bh
        return m.group(0) if hit else ""
    s = re.sub(r'<path[^>]* d="([^"]+)"/>\s*', inside, s)
    s = s.replace('<svg ', f'<svg role="img" aria-label="{name}" ', 1)
    out.write_text(s)
    print(f"{out.name}: {bw:.0f}x{bh:.0f} units")

def split_owls():
    img, vb = render(SRC / "owl-sequence.svg"); w, h = img.size
    scale = vb[2] / w
    m = ink_mask(img)
    cols = [any(m[y][x] for y in range(h)) for x in range(w)]
    rs = merge_to(runs(cols, int(w * 0.01)), 7)
    assert len(rs) == 7, rs
    items = []
    for x0, x1 in rs:
        ys = [y for y in range(h) if any(m[y][x] for x in range(x0, x1 + 1))]
        items.append((x0, x1, min(ys), max(ys)))
    # Each stage in its own tight box; the card gives each stage its own height (72 px for
    # the egg up to 150 px for the full owl), so the owl still grows and the egg stays readable.
    pad = int(w * 0.006)
    svg = (SRC / "owl-sequence.svg").read_text()
    for n, (x0, x1, y0, y1) in enumerate(items, 1):
        write_crop(svg, vb, (x0 - pad, y0 - pad, x1 + pad, y1 + pad), scale,
                   HERE / f"owl-{n}.svg", f"Owl stage {n} of 7")

CAUSES = ["anxiety", "motivation", "fatigue", "distraction", "uncertain", "unsure"]
def split_icons():
    img, vb = render(SRC / "cause-icons.svg"); w, h = img.size
    scale = vb[2] / w
    m = ink_mask(img)
    rows = merge_to(runs([any(m[y]) for y in range(h)], int(h * 0.01)), 3)
    assert len(rows) == 3, rows
    svg = (SRC / "cause-icons.svg").read_text()
    k = 0
    for ry0, ry1 in rows:
        cols = [any(m[y][x] for y in range(ry0, ry1 + 1)) for x in range(w)]
        for cx0, cx1 in merge_to(runs(cols, int(w * 0.01)), 2):
            ys = [y for y in range(ry0, ry1 + 1) if any(m[y][x] for x in range(cx0, cx1 + 1))]
            y0, y1 = min(ys), max(ys)
            # Tight box plus a small margin: a square box would pull the neighbours in.
            pad = max(cx1 - cx0, y1 - y0) * 0.05
            write_crop(svg, vb, (cx0 - pad, y0 - pad, cx1 + pad, y1 + pad), scale,
                       HERE / f"cause-{CAUSES[k]}.svg", CAUSES[k]); k += 1
    assert k == 6, k

if __name__ == "__main__":
    raise SystemExit("retired: see the docstring")
