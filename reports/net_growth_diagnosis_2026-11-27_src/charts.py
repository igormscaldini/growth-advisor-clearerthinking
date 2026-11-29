"""Inline-SVG and HTML chart pieces for the net-growth report. No numbers of their own: every value is
passed in by build_report.py. Marks follow the dataviz rules used across the reports: thin columns with a
rounded data end, a 2px surface gap between touching fills, 2px lines with ringed end dots, no gridlines,
no frame, text in text inks only, and every mark carries a hover / keyboard tooltip (data-tip)."""
import html
import math

W = 720


def esc(text) -> str:
    return html.escape(str(text), quote=True)


def compact(value: float) -> str:
    """1,284 -> 1.3K, 12,900 -> 12.9K, 950 -> 950 (axis ticks and cap labels)."""
    if abs(value) >= 10_000:
        return f"{value / 1000:.0f}K" if abs(value) >= 100_000 else f"{value / 1000:.1f}K".replace(".0K", "K")
    if abs(value) >= 1000:
        return f"{value / 1000:.1f}K".replace(".0K", "K")
    return f"{value:,.0f}" if float(value).is_integer() else f"{value:,.1f}"


def nice_ticks(peak: float, target: int = 4) -> list:
    """0 and up to `target` round steps that reach at least `peak`."""
    if peak <= 0:
        return [0]
    raw = peak / target
    power = 10 ** math.floor(math.log10(raw))
    step = next(m * power for m in (1, 2, 2.5, 5, 10) if m * power >= raw)
    count = math.ceil(peak / step)
    return [round(step * i, 6) for i in range(count + 1)]


def _column(x: float, y: float, w: float, h: float, base_y: float, rounded: bool) -> str:
    """A column from base_y up to y: square at the baseline, 4px rounded at the data end."""
    r = min(4, w / 2, h) if rounded else 0
    return (f"M{x:.1f},{base_y:.1f} V{y + r:.1f} Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f} "
            f"H{x + w - r:.1f} Q{x + w:.1f},{y:.1f} {x + w:.1f},{y + r:.1f} V{base_y:.1f} Z")


def legend(items: list, line: bool = False) -> str:
    """[(name, css colour)] as a row of swatches: a rectangle for fills, a short stroke for lines."""
    key = "key line" if line else "key"
    return '<div class="legend">' + "".join(
        f'<span><i class="{key}" style="background:{color}"></i>{esc(name)}</span>' for name, color in items) + "</div>"


def columns(labels: list, series: list, *, stacked: bool = False, height: int = 280, cap: str = "none",
            fmt=compact, aria: str = "", sublabels: list = None, unit: str = "") -> str:
    """Grouped or stacked columns. `series` = [(name, values, css colour)]. `cap`: "none", "all" (a value
    on every column: single series only) or "total" (the stack's total on its cap). `sublabels` adds a
    second line under chosen x labels (a year, a partial-month note)."""
    left, right, top, bottom = 46, 10, 26, 44 if sublabels else 30
    plot_h = height - top - bottom
    band = (W - left - right) / len(labels)
    n = len(series)
    if stacked:
        peak = max(sum(max(s[1][i], 0) for s in series) for i in range(len(labels)))
    else:
        peak = max(max(s[1]) for s in series)
    ticks = nice_ticks(peak)
    scale = plot_h / ticks[-1]
    base_y = top + plot_h
    col_w = min(24, band * 0.5) if stacked or n == 1 else min(18, (band * 0.72 - 2 * (n - 1)) / n)
    out = [f'<svg viewBox="0 0 {W} {height}" role="img" aria-label="{esc(aria)}" class="chart">']
    for t in ticks:
        y = base_y - t * scale
        out.append(f'<text x="{left - 8}" y="{y + 4:.1f}" class="tick" text-anchor="end">{compact(t)}</text>')
    out.append(f'<line x1="{left}" y1="{base_y}" x2="{W - right}" y2="{base_y}" class="axis"/>')
    for i, label in enumerate(labels):
        cx = left + band * (i + 0.5)
        if stacked:
            y = base_y
            live = [(name, max(values[i], 0), color) for name, values, color in series if max(values[i], 0) > 0]
            for k, (name, value, color) in enumerate(live):
                h = value * scale
                top_y = y - h
                gap = 2 if k < len(live) - 1 else 0  # the surface gap sits above every segment but the last
                seg_h = max(h - gap, 0.5)
                d = _column(cx - col_w / 2, top_y + gap, col_w, seg_h, y, rounded=k == len(live) - 1)
                out.append(f'<path d="{d}" fill="{color}" class="mark" tabindex="0" '
                           f'data-tip="{esc(label)}|{esc(name)}: {value:,.0f}{esc(unit)}"/>')
                y = top_y
            if cap == "total":
                total = sum(v for _, v, _ in live)
                out.append(f'<text x="{cx:.1f}" y="{y - 6:.1f}" class="cap" text-anchor="middle">{fmt(total)}</text>')
        else:
            group_w = col_w * n + 2 * (n - 1)
            for k, (name, values, color) in enumerate(series):
                x = cx - group_w / 2 + k * (col_w + 2)
                h = max(values[i] * scale, 0.5)
                out.append(f'<path d="{_column(x, base_y - h, col_w, h, base_y, True)}" fill="{color}" class="mark" '
                           f'tabindex="0" data-tip="{esc(label)}|{esc(name)}: {fmt(values[i]) if cap == "all" and fmt is not compact else format(values[i], ",.0f") if float(values[i]).is_integer() else values[i]}{esc(unit)}"/>')
                if cap == "all":
                    out.append(f'<text x="{x + col_w / 2:.1f}" y="{base_y - h - 6:.1f}" class="cap" '
                               f'text-anchor="middle">{fmt(values[i])}</text>')
        out.append(f'<text x="{cx:.1f}" y="{base_y + 17}" class="xlab" text-anchor="middle">{esc(label)}</text>')
        if sublabels and sublabels[i]:
            out.append(f'<text x="{cx:.1f}" y="{base_y + 31}" class="xsub" text-anchor="middle">{esc(sublabels[i])}</text>')
    out.append("</svg>")
    return "".join(out)


def lines(labels: list, series: list, *, height: int = 280, aria: str = "", sublabels: list = None,
          end_labels: bool = True) -> str:
    """One 2px line per series ([(name, values, css colour)]) with a ringed end dot and, at the right edge,
    the series name and last value. A transparent band per x position carries the tooltip for every series."""
    left, right, top, bottom = 46, 150 if end_labels else 14, 20, 44 if sublabels else 30
    plot_h = height - top - bottom
    plot_w = W - left - right
    step = plot_w / (len(labels) - 1)
    ticks = nice_ticks(max(max(v for v in s[1] if v is not None) for s in series))
    scale = plot_h / ticks[-1]
    base_y = top + plot_h
    xs = [left + step * i for i in range(len(labels))]
    out = [f'<svg viewBox="0 0 {W} {height}" role="img" aria-label="{esc(aria)}" class="chart">']
    for t in ticks:
        out.append(f'<text x="{left - 8}" y="{base_y - t * scale + 4:.1f}" class="tick" text-anchor="end">{compact(t)}</text>')
    out.append(f'<line x1="{left}" y1="{base_y}" x2="{left + plot_w}" y2="{base_y}" class="axis"/>')
    ends = []
    for name, values, color in series:
        pts = [(xs[i], base_y - v * scale) for i, v in enumerate(values) if v is not None]
        out.append(f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pts)}" fill="none" stroke="{color}" '
                   f'stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>')
        ex, ey = pts[-1]
        out.append(f'<circle cx="{ex:.1f}" cy="{ey:.1f}" r="5" class="ring" fill="{color}"/>')
        ends.append([ey, name, values[-1], color])
    if end_labels:
        ends.sort()
        for k in range(1, len(ends)):  # keep the labels 30px apart, leader lines mark any that moved
            ends[k].append(max(ends[k][0], ends[k - 1][-1] + 30) if len(ends[k - 1]) == 5 else max(ends[k][0], ends[k - 1][0] + 30))
        if len(ends[0]) == 4:
            ends[0].append(ends[0][0])
        for ey, name, last, color, ly in ends:
            x0 = left + plot_w
            if abs(ly - ey) > 1:
                out.append(f'<line x1="{x0 + 7}" y1="{ey:.1f}" x2="{x0 + 14}" y2="{ly - 4:.1f}" class="leader"/>')
            out.append(f'<text x="{x0 + 16}" y="{ly - 2:.1f}" class="endval">{compact(last)}</text>')
            out.append(f'<text x="{x0 + 16}" y="{ly + 11:.1f}" class="endname">{esc(name)}</text>')
    for i, label in enumerate(labels):
        tip = esc(label + (" " + sublabels[i] if sublabels and sublabels[i] else "")) + "|" + "|".join(
            f"{esc(name)}: {values[i]:,.0f}" for name, values, _ in series if values[i] is not None)
        out.append(f'<rect x="{xs[i] - step / 2:.1f}" y="{top}" width="{step:.1f}" height="{plot_h}" class="hit" '
                   f'tabindex="0" data-tip="{tip}"/>')
        out.append(f'<text x="{xs[i]:.1f}" y="{base_y + 17}" class="xlab" text-anchor="middle">{esc(label)}</text>')
        if sublabels and sublabels[i]:
            out.append(f'<text x="{xs[i]:.1f}" y="{base_y + 31}" class="xsub" text-anchor="middle">{esc(sublabels[i])}</text>')
    out.append("</svg>")
    return "".join(out)


def segmented_rows(rows: list, parts: list, *, unit: str = "") -> str:
    """One tall segmented bar per row. `parts` = [(key, name, css colour, ink)], `rows` =
    [(label, note, {key: value})]; widths are each value's share of the row total. A block prints its
    value only when it is wide enough to hold it; every value is also in the tooltip and the table."""
    out = ['<div class="seg">']
    for label, note, values in rows:
        total = sum(values[k] for k, *_ in parts)
        out.append(f'<div class="seg-row"><div class="seg-label">{esc(label)}<small>{esc(note)}</small></div>'
                   f'<div class="seg-bar" role="img" aria-label="{esc(label)}: '
                   + ", ".join(f"{esc(name)} {values[k]:g}" for k, name, *_ in parts) + '">')
        for k, name, color, ink in parts:
            if values[k] <= 0:
                continue
            share = 100 * values[k] / total
            text = f"{values[k]:.0f}" if share >= 6 else ""
            out.append(f'<span class="mark" tabindex="0" style="flex:{values[k]:.3f} 1 0;background:{color};color:{ink}" '
                       f'data-tip="{esc(label)}|{esc(name)}: {values[k]:g}{esc(unit)}">{text}</span>')
        out.append("</div></div>")
    out.append("</div>")
    return "".join(out)
