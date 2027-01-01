"""A small builder for a native Google Slides deck through the Slides API.

Everything it draws is an ordinary Slides object (text boxes, shapes, tables, lines), so the deck can
be edited by hand afterwards with no linked file behind it. Charts are drawn from shapes, to scale.
Positions are in inches on the default 10 x 5.625 in page. The pure helpers (markup, text fit, chart
geometry) are tested in tests/test_year_review_2026.py; the Deck class only assembles requests.

    deck = Deck()
    deck.slide("s01", notes="what to say")
    deck.text("s01", "s01_title", 0.5, 0.4, 9, 1.0, "A title with **bold** words", size=28)
    ...
    deck.publish(slides_service, "Deck title")   # -> presentation id

Once someone has edited the deck by hand (moved a slide, restyled one), publish() would undo it, since it
replaces every slide. deck.update_slides(slides_service, presentation_id, ["s03"]) replaces only the
named slides, each where it stands in the live deck, and leaves the rest alone.
"""
from __future__ import annotations

import copy
import re

EMU_PER_INCH = 914400
PAGE_W, PAGE_H = 10.0, 5.625
INSET = 0.1               # a Slides text box pads its text by 0.1 in on every side
LINE_HEIGHT = 1.2
CHAR_EM, CHAR_EM_BOLD = 0.52, 0.57   # average glyph width over font size (Inter runs wider than Arial)


# ---------- pure helpers ----------

def emu(inches: float) -> int:
    return int(round(inches * EMU_PER_INCH))


def rgb(hex_color: str) -> dict:
    h = hex_color.lstrip("#")
    return {"red": int(h[0:2], 16) / 255, "green": int(h[2:4], 16) / 255, "blue": int(h[4:6], 16) / 255}


def parse_bold(text: str):
    """'a **b** c' -> ('a b c', [(2, 3)]): the text without the marks and the bold spans as
    (start, end) offsets into it."""
    plain, spans, pos = [], [], 0
    for i, part in enumerate(re.split(r"\*\*", text)):
        if i % 2 == 1 and part:
            spans.append((pos, pos + len(part)))
        plain.append(part)
        pos += len(part)
    return "".join(plain), spans


BULLET_HANG_EM = 0.55  # Slides draws a bullet this far left of the paragraph's first-line indent


def bullet_indent(size_pt: float) -> float:
    """Inches from the box edge to the text of a bulleted paragraph."""
    return round(size_pt * 1.3 / 72, 4)


def lines_needed(text: str, width_in: float, size_pt: float, bold: bool = False, indent_in: float = 0.0) -> int:
    """A cautious estimate of the lines a text takes in a column width_in wide."""
    em = CHAR_EM_BOLD if bold else CHAR_EM
    per_line = max(int((width_in - indent_in) * 72 / (size_pt * em)), 1)
    return sum(max(1, -(-len(para) // per_line)) for para in text.split("\n"))


def height_needed(text: str, width_in: float, size_pt: float, bold: bool = False, space_below_pt: float = 0,
                  indent_in: float = 0.0, line_spacing: float = LINE_HEIGHT) -> float:
    """Inches of height the text takes (no box padding)."""
    paragraphs = len(text.split("\n"))
    lines = lines_needed(text, width_in, size_pt, bold, indent_in)
    return (lines * size_pt * line_spacing + (paragraphs - 1) * space_below_pt) / 72


def bar_lengths(values: list, longest: float) -> list:
    """Bar lengths in inches, the largest value taking `longest`. Negative values are refused."""
    if any(v < 0 for v in values):
        raise ValueError("bars cannot be negative")
    top = max(values) if values else 0
    return [round(longest * v / top, 4) if top else 0.0 for v in values]


def stack_heights(columns: list, tallest: float) -> list:
    """Segment heights in inches for stacked columns ([[v, v, ...], ...]); the largest column total
    takes `tallest`."""
    top = max((sum(c) for c in columns), default=0)
    return [[round(tallest * v / top, 4) if top else 0.0 for v in c] for c in columns]


# ---------- the deck ----------

def requests_by_slide(requests: list) -> dict:
    """{slide id: its requests, in order}. A Deck writes one slide after the other, so everything
    between two createSlide requests belongs to the first of them."""
    parts, current = {}, None
    for request in requests:
        (kind, body), = request.items()
        if kind == "createSlide":
            current = body["objectId"]
            parts[current] = []
        if current is None:
            raise ValueError("a request comes before the first slide")
        parts[current].append(request)
    return parts


def replace_in_place(live_order: list, requests: list, slide_ids: list) -> tuple:
    """(deletes, creates): the requests that replace only slide_ids, each at the position it has in
    the live deck (live_order = the deck's slide ids as they stand), so a slide order set by hand and
    every other slide stay as they are. The slides come back lowest position first: with the others
    in place and the earlier ones already back, each position is final when it is used."""
    parts = requests_by_slide(requests)
    wanted = list(dict.fromkeys(slide_ids))
    unknown = [sid for sid in wanted if sid not in parts or sid not in live_order]
    if unknown:
        raise ValueError(f"not a slide of both the builder and the deck: {unknown}")
    if not wanted:
        raise ValueError("no slide named")
    if len(wanted) >= len(live_order):
        raise ValueError("this would empty the deck: rebuild it with publish() instead")
    position = {sid: index for index, sid in enumerate(live_order)}
    wanted.sort(key=position.get)
    creates = []
    for sid in wanted:
        part = copy.deepcopy(parts[sid])
        part[0]["createSlide"]["insertionIndex"] = position[sid]
        creates += part
    return [{"deleteObject": {"objectId": sid}} for sid in wanted], creates


class Deck:
    def __init__(self, font="Inter", ink="#233B47", muted="#5B6770", background="#FFFFFF"):
        self.font, self.ink, self.muted, self.background = font, ink, muted, background
        self.requests, self.notes, self.ids, self.warnings, self.slides = [], {}, set(), [], []

    # ----- bookkeeping -----
    def _new(self, oid: str) -> str:
        if oid in self.ids or not 5 <= len(oid) <= 50:
            raise ValueError(f"object id {oid!r} is reused or not 5 to 50 characters")
        self.ids.add(oid)
        return oid

    def _props(self, sid, x, y, w, h, flip_y=False):
        return {"pageObjectId": sid,
                "size": {"width": {"magnitude": emu(w), "unit": "EMU"}, "height": {"magnitude": emu(h), "unit": "EMU"}},
                "transform": {"scaleX": 1, "scaleY": -1 if flip_y else 1, "translateX": emu(x), "translateY": emu(y),
                              "unit": "EMU"}}

    def _check(self, oid, x, y, w, h):
        if x < -0.01 or y < -0.01 or x + w > PAGE_W + 0.01 or y + h > PAGE_H + 0.01:
            self.warnings.append(f"{oid}: outside the page ({x:.2f}, {y:.2f}, {w:.2f} x {h:.2f})")

    # ----- slides -----
    def slide(self, sid: str, background: str | None = None, notes: str = "") -> str:
        self._new(sid)
        self.slides.append(sid)
        self.requests.append({"createSlide": {"objectId": sid, "slideLayoutReference": {"predefinedLayout": "BLANK"}}})
        self.requests.append({"updatePageProperties": {
            "objectId": sid, "fields": "pageBackgroundFill.solidFill.color",
            "pageProperties": {"pageBackgroundFill": {"solidFill": {"color": {"rgbColor": rgb(background or self.background)}}}}}})
        if notes:
            self.notes[sid] = notes
        return sid

    # ----- text -----
    def _write(self, oid, text, size, bold, color, align, bullets, space_below, line_spacing, italic=False, cell=None):
        """insertText plus its styling, for a shape or (with cell) a table cell."""
        plain, spans = parse_bold(text)
        if not plain:
            return
        target = {"objectId": oid, **({"cellLocation": cell} if cell else {})}
        self.requests.append({"insertText": {**target, "text": plain, "insertionIndex": 0}})
        style = {"fontFamily": self.font, "fontSize": {"magnitude": size, "unit": "PT"}, "bold": bold, "italic": italic,
                 "foregroundColor": {"opaqueColor": {"rgbColor": rgb(color or self.ink)}}}
        self.requests.append({"updateTextStyle": {**target, "textRange": {"type": "ALL"}, "style": style,
                                                  "fields": "fontFamily,fontSize,bold,italic,foregroundColor"}})
        for start, end in spans:
            self.requests.append({"updateTextStyle": {
                **target, "textRange": {"type": "FIXED_RANGE", "startIndex": start, "endIndex": end},
                "style": {"bold": True}, "fields": "bold"}})
        fields = "alignment,lineSpacing,spaceBelow,spacingMode"
        # NEVER_COLLAPSE: by default Slides drops the space between the items of a list.
        paragraph = {"alignment": align, "lineSpacing": line_spacing * 100 / LINE_HEIGHT * 1.0 if line_spacing else 100,
                     "spaceBelow": {"magnitude": space_below, "unit": "PT"}, "spacingMode": "NEVER_COLLAPSE"}
        if bullets:
            # Bullets first: creating them resets the spacing mode and indents the text 0.5 in. Slides draws
            # the bullet about half an em LEFT of indentFirstLine (measured on a rendered slide), so that
            # indent puts the bullet at the box edge and indentStart keeps the text close to it.
            self.requests.append({"createParagraphBullets": {**target, "textRange": {"type": "ALL"},
                                                             "bulletPreset": "BULLET_DISC_CIRCLE_SQUARE"}})
            paragraph["indentFirstLine"] = {"magnitude": round(size * BULLET_HANG_EM, 2), "unit": "PT"}
            paragraph["indentStart"] = {"magnitude": round(bullet_indent(size) * 72, 2), "unit": "PT"}
            fields += ",indentFirstLine,indentStart"
        self.requests.append({"updateParagraphStyle": {**target, "textRange": {"type": "ALL"}, "style": paragraph, "fields": fields}})

    def text(self, sid, oid, x, y, w, h, text, size=16, bold=False, color=None, align="START", anchor="TOP",
             bullets=False, space_below=0, line_spacing=LINE_HEIGHT, italic=False):
        """A text box whose TEXT occupies (x, y, w, h): the box itself is drawn one inset wider on
        every side, so text lines up with shapes placed at the same x."""
        self._new(oid)
        plain, _ = parse_bold(text)
        need = height_needed(plain, w, size, bold, space_below, bullet_indent(size) if bullets else 0.0, line_spacing)
        if need > h + 0.02:
            self.warnings.append(f"{oid}: text needs about {need:.2f} in, the box has {h:.2f} in")
        self._check(oid, x - INSET, y - INSET, w + 2 * INSET, h + 2 * INSET)
        self.requests.append({"createShape": {"objectId": oid, "shapeType": "TEXT_BOX",
                                              "elementProperties": self._props(sid, x - INSET, y - INSET, w + 2 * INSET, h + 2 * INSET)}})
        self.requests.append({"updateShapeProperties": {"objectId": oid, "fields": "contentAlignment",
                                                        "shapeProperties": {"contentAlignment": anchor}}})
        self._write(oid, text, size, bold, color, align, bullets, space_below, line_spacing, italic)
        return oid

    # ----- shapes -----
    def box(self, sid, oid, x, y, w, h, fill, rounded=False, ellipse=False, text=None, size=14, bold=False, color=None,
            align="CENTER", anchor="MIDDLE"):
        self._new(oid)
        self._check(oid, x, y, w, h)
        shape = "ELLIPSE" if ellipse else "ROUND_RECTANGLE" if rounded else "RECTANGLE"
        self.requests.append({"createShape": {"objectId": oid, "shapeType": shape, "elementProperties": self._props(sid, x, y, w, h)}})
        self.requests.append({"updateShapeProperties": {
            "objectId": oid, "fields": "shapeBackgroundFill.solidFill.color,outline.propertyState,contentAlignment",
            "shapeProperties": {"shapeBackgroundFill": {"solidFill": {"color": {"rgbColor": rgb(fill)}}},
                                "outline": {"propertyState": "NOT_RENDERED"}, "contentAlignment": anchor}}})
        if text:
            self._write(oid, text, size, bold, color, align, False, 0, LINE_HEIGHT)
        return oid

    def line(self, sid, oid, x1, y1, x2, y2, color="#BFC6CB", weight=1.0, dash="SOLID"):
        """A straight line from (x1, y1) to (x2, y2), left to right."""
        self._new(oid)
        if x2 < x1:
            x1, y1, x2, y2 = x2, y2, x1, y1
        rising = y2 < y1
        self.requests.append({"createLine": {"objectId": oid, "lineCategory": "STRAIGHT",
                                             "elementProperties": self._props(sid, x1, y1, x2 - x1, abs(y2 - y1), flip_y=rising)}})
        self.requests.append({"updateLineProperties": {
            "objectId": oid, "fields": "lineFill.solidFill.color,weight,dashStyle",
            "lineProperties": {"lineFill": {"solidFill": {"color": {"rgbColor": rgb(color)}}},
                               "weight": {"magnitude": weight, "unit": "PT"}, "dashStyle": dash}}})
        return oid

    def group(self, oid, children):
        if len(children) >= 2:
            self.requests.append({"groupObjects": {"groupObjectId": self._new(oid), "childrenObjectIds": list(children)}})

    # ----- tables -----
    def table(self, sid, oid, x, y, col_widths, rows, size=14, row_h=0.42, aligns=None, bold_first_col=True,
              highlight_rows=(), highlight="#EAF3FE", rule="#DDE2E6", bold_rows=(), header_size=None):
        """A table with a bold header row, rules between rows only, numbers right-aligned by `aligns`.
        row_h is the minimum row height in inches (a float or one per row)."""
        self._new(oid)
        n_rows, n_cols = len(rows), len(col_widths)
        heights = row_h if isinstance(row_h, (list, tuple)) else [row_h] * n_rows
        aligns = aligns or ["START"] * n_cols
        self._check(oid, x, y, sum(col_widths), sum(heights))
        self.requests.append({"createTable": {"objectId": oid, "rows": n_rows, "columns": n_cols,
                                              "elementProperties": self._props(sid, x, y, sum(col_widths), sum(heights))}})
        for c, width in enumerate(col_widths):
            self.requests.append({"updateTableColumnProperties": {
                "objectId": oid, "columnIndices": [c], "fields": "columnWidth",
                "tableColumnProperties": {"columnWidth": {"magnitude": emu(width), "unit": "EMU"}}}})
        for r, height in enumerate(heights):
            self.requests.append({"updateTableRowProperties": {
                "objectId": oid, "rowIndices": [r], "fields": "minRowHeight",
                "tableRowProperties": {"minRowHeight": {"magnitude": emu(height), "unit": "EMU"}}}})
        whole = {"location": {"rowIndex": 0, "columnIndex": 0}, "rowSpan": n_rows, "columnSpan": n_cols}
        self.requests.append({"updateTableCellProperties": {
            "objectId": oid, "tableRange": whole, "fields": "tableCellBackgroundFill.solidFill.color,contentAlignment",
            "tableCellProperties": {"tableCellBackgroundFill": {"solidFill": {"color": {"rgbColor": rgb(self.background)}}},
                                    "contentAlignment": "MIDDLE"}}})
        for r in highlight_rows:
            self.requests.append({"updateTableCellProperties": {
                "objectId": oid, "tableRange": {"location": {"rowIndex": r, "columnIndex": 0}, "rowSpan": 1, "columnSpan": n_cols},
                "fields": "tableCellBackgroundFill.solidFill.color",
                "tableCellProperties": {"tableCellBackgroundFill": {"solidFill": {"color": {"rgbColor": rgb(highlight)}}}}}})
        border = lambda position, color, weight: {"updateTableBorderProperties": {  # noqa: E731
            "objectId": oid, "tableRange": whole, "borderPosition": position,
            "fields": "tableBorderFill.solidFill.color,weight,dashStyle",
            "tableBorderProperties": {"tableBorderFill": {"solidFill": {"color": {"rgbColor": rgb(color)}}},
                                      "weight": {"magnitude": weight, "unit": "PT"}, "dashStyle": "SOLID"}}}
        self.requests.append(border("ALL", self.background, 1))
        for r in highlight_rows:
            if n_cols > 1:
                self.requests.append({"updateTableBorderProperties": {
                    "objectId": oid, "borderPosition": "INNER_VERTICAL",
                    "tableRange": {"location": {"rowIndex": r, "columnIndex": 0}, "rowSpan": 1, "columnSpan": n_cols},
                    "fields": "tableBorderFill.solidFill.color",
                    "tableBorderProperties": {"tableBorderFill": {"solidFill": {"color": {"rgbColor": rgb(highlight)}}}}}})
        self.requests.append(border("INNER_HORIZONTAL", rule, 1))
        self.requests.append({"updateTableBorderProperties": {
            "objectId": oid, "borderPosition": "BOTTOM",
            "tableRange": {"location": {"rowIndex": 0, "columnIndex": 0}, "rowSpan": 1, "columnSpan": n_cols},
            "fields": "tableBorderFill.solidFill.color,weight,dashStyle",
            "tableBorderProperties": {"tableBorderFill": {"solidFill": {"color": {"rgbColor": rgb(self.ink)}}},
                                      "weight": {"magnitude": 1, "unit": "PT"}, "dashStyle": "SOLID"}}})
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                value = str(value)
                bold = r == 0 or r in bold_rows or (bold_first_col and c == 0)
                cell_size = header_size if (r == 0 and header_size) else size
                plain, _ = parse_bold(value)
                lines = lines_needed(plain, col_widths[c] - 2 * INSET, cell_size, bold)
                if lines * cell_size * LINE_HEIGHT / 72 + 2 * INSET > heights[r] + 0.02:
                    self.warnings.append(f"{oid} r{r} c{c}: {lines} lines will grow the row past {heights[r]:.2f} in")
                self._write(oid, value, cell_size, bold, None, aligns[c], False, 0, LINE_HEIGHT,
                            cell={"rowIndex": r, "columnIndex": c})
        return oid

    # ----- charts drawn from shapes -----
    def hbar_chart(self, sid, prefix, x, y, w, rows, label_w, value_w, bar_h=0.26, gap=0.13, size=14,
                   accent="#0885F8", gray="#C4CCD1", axis="#BFC6CB"):
        """Horizontal bars, largest first as given. rows = [(label, value, value text, accented)].
        Labels sit right-aligned before the bars, each value right after its bar. Returns the bottom y."""
        lengths = bar_lengths([r[1] for r in rows], w - label_w - value_w)
        x0, pitch, made = x + label_w, bar_h + gap, []
        for i, ((label, _, shown, accented), length) in enumerate(zip(rows, lengths)):
            top = y + i * pitch
            made.append(self.text(sid, f"{prefix}_l{i}", x, top, label_w - 0.12, bar_h, label, size=size, align="END", anchor="MIDDLE"))
            made.append(self.box(sid, f"{prefix}_b{i}", x0, top, max(length, 0.02), bar_h, accent if accented else gray))
            made.append(self.text(sid, f"{prefix}_v{i}", x0 + max(length, 0.02) + 0.08, top, value_w - 0.08, bar_h, shown,
                                  size=size, bold=accented, anchor="MIDDLE"))
        bottom = y + len(rows) * pitch - gap
        made.append(self.line(sid, f"{prefix}_axis", x0, y - 0.05, x0, bottom + 0.05, color=axis))
        self.group(f"{prefix}_group", made)
        return bottom

    def stacked_columns(self, sid, prefix, x, y, w, h, categories, series, colors, totals=None, size=14, gap_ratio=0.5,
                        axis="#BFC6CB", label_size=None):
        """Stacked columns over a category axis. series = [[value per category], ...] bottom to top,
        colors one per series, totals = text above each column (None to skip one)."""
        n = len(categories)
        label_size = label_size or size
        label_h = size * LINE_HEIGHT / 72
        plot_h = h - label_h - 0.1 - (label_size * LINE_HEIGHT / 72 + 0.05 if totals else 0)
        base = y + h - label_h - 0.1
        pitch = w / n
        bar_w = pitch / (1 + gap_ratio)
        heights = stack_heights([[s[i] for s in series] for i in range(n)], plot_h)
        made = []
        for i, name in enumerate(categories):
            left, top = x + i * pitch + (pitch - bar_w) / 2, base
            for k, seg in enumerate(heights[i]):
                if seg >= 0.004:
                    top -= seg
                    made.append(self.box(sid, f"{prefix}_c{i}s{k}", left, top, bar_w, seg, colors[k]))
            made.append(self.text(sid, f"{prefix}_x{i}", x + i * pitch, base + 0.08, pitch, label_h, name, size=size,
                                  align="CENTER", color=self.muted))
            if totals and totals[i]:
                made.append(self.text(sid, f"{prefix}_t{i}", x + i * pitch - 0.15, top - label_size * LINE_HEIGHT / 72 - 0.04,
                                      pitch + 0.3, label_size * LINE_HEIGHT / 72, totals[i], size=label_size, align="CENTER"))
        made.append(self.line(sid, f"{prefix}_axis", x, base, x + w, base, color=axis))
        self.group(f"{prefix}_group", made)
        return base

    def line_chart(self, sid, prefix, x, y, w, h, points, labels, color="#0885F8", size=14, axis="#BFC6CB", weight=2.25,
                   x_labels=None):
        """One line through `points` (values, evenly spaced), on a zero baseline. labels = {index: (text,
        "above" | "below" | "left" | "right")}; x_labels = {index: text} under the axis."""
        top_value = max(points)
        label_h = size * LINE_HEIGHT / 72
        base = y + h - label_h - 0.1
        plot_h = base - y - label_h - 0.1
        step = w / (len(points) - 1)
        xy = [(x + i * step, base - plot_h * v / top_value) for i, v in enumerate(points)]
        made = [self.line(sid, f"{prefix}_axis", x, base, x + w, base, color=axis)]
        for i in range(len(xy) - 1):
            made.append(self.line(sid, f"{prefix}_seg{i}", xy[i][0], xy[i][1], xy[i + 1][0], xy[i + 1][1], color=color, weight=weight))
        for i, (text, where) in labels.items():
            px, py = xy[i]
            made.append(self.box(sid, f"{prefix}_dot{i}", px - 0.045, py - 0.045, 0.09, 0.09, color, ellipse=True))
            if where == "right":
                made.append(self.text(sid, f"{prefix}_lab{i}", px + 0.1, py - label_h / 2, 1.3, label_h, text, size=size, bold=True, color=color))
            elif where == "left":
                made.append(self.text(sid, f"{prefix}_lab{i}", px - 0.1 - 0.75, py - label_h / 2, 0.75, label_h, text, size=size,
                                      bold=True, color=color, align="END"))
            else:
                dy = -label_h - 0.08 if where == "above" else 0.08
                made.append(self.text(sid, f"{prefix}_lab{i}", px - 0.75, py + dy, 1.5, label_h, text, size=size, bold=True,
                                      color=color, align="CENTER"))
        for i, text in (x_labels or {}).items():
            made.append(self.text(sid, f"{prefix}_x{i}", xy[i][0] - 0.5, base + 0.08, 1.0, label_h, text, size=size,
                                  align="CENTER", color=self.muted))
        self.group(f"{prefix}_group", made)
        return base

    # ----- publishing -----
    def publish(self, slides_api, title: str, presentation_id: str | None = None) -> str:
        """Create the presentation (or rebuild presentation_id: every slide in it is replaced) and
        write the speaker notes. Returns the presentation id."""
        if presentation_id:
            deck = slides_api.presentations().get(presentationId=presentation_id, fields="slides.objectId").execute()
        else:
            deck = slides_api.presentations().create(body={"title": title}).execute()
            presentation_id = deck["presentationId"]
        stale = [{"deleteObject": {"objectId": s["objectId"]}} for s in deck.get("slides", [])]
        # Old slides go after the new ones exist (a deck cannot be left empty), in one atomic batch;
        # a rebuild first renames nothing, so the old ids must differ from the new: they are removed
        # in a batch of their own when they clash.
        clash = {s["objectId"] for s in deck.get("slides", [])} & self.ids
        if clash:
            slides_api.presentations().batchUpdate(presentationId=presentation_id, body={"requests": [
                {"createSlide": {"objectId": "tmp_holding_slide"}}] + stale}).execute()
            stale = [{"deleteObject": {"objectId": "tmp_holding_slide"}}]
        slides_api.presentations().batchUpdate(presentationId=presentation_id, body={"requests": self.requests + stale}).execute()
        self._write_notes(slides_api, presentation_id, set(self.notes))
        return presentation_id

    def update_slides(self, slides_api, presentation_id: str, slide_ids: list) -> list:
        """Replace only the named slides of an existing deck, each where it stands, and write their
        speaker notes. Hand edits on those slides are lost; the other slides and the slide order are
        not touched. Google refuses the first write if the deck changed since it was read. Returns the
        deck's slide order."""
        live = slides_api.presentations().get(presentationId=presentation_id, fields="revisionId,slides.objectId").execute()
        order = [s["objectId"] for s in live["slides"]]
        deletes, creates = replace_in_place(order, self.requests, slide_ids)
        # two batches: a slide's id is reused by its replacement, so the old one has to be gone first
        slides_api.presentations().batchUpdate(presentationId=presentation_id, body={
            "requests": deletes, "writeControl": {"requiredRevisionId": live["revisionId"]}}).execute()
        slides_api.presentations().batchUpdate(presentationId=presentation_id, body={"requests": creates}).execute()
        self._write_notes(slides_api, presentation_id, set(slide_ids))
        return order

    def _write_notes(self, slides_api, presentation_id: str, slide_ids: set) -> None:
        """Speaker notes of the given slides, which must be new (their notes empty)."""
        wanted = {sid for sid in slide_ids if self.notes.get(sid)}
        if not wanted:
            return
        pages = slides_api.presentations().get(
            presentationId=presentation_id,
            fields="slides(objectId,slideProperties.notesPage.notesProperties.speakerNotesObjectId)").execute()["slides"]
        notes = [{"insertText": {"objectId": p["slideProperties"]["notesPage"]["notesProperties"]["speakerNotesObjectId"],
                                 "text": self.notes[p["objectId"]], "insertionIndex": 0}}
                 for p in pages if p["objectId"] in wanted]
        slides_api.presentations().batchUpdate(presentationId=presentation_id, body={"requests": notes}).execute()
