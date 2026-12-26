"""Builds the Google Sheet "Unstuck: review map" from review_content.py: the flow map of every path, one row
per screen with feedback columns for Spencer and Travis, the owl stages, and what is new.

    .venv/bin/python reports/unstuck_review_sheet_2026-12-26_src/review_sheet.py             # create it
    .venv/bin/python reports/unstuck_review_sheet_2026-12-26_src/review_sheet.py --rebuild   # write it again
    .venv/bin/python reports/unstuck_review_sheet_2026-12-26_src/review_sheet.py --check     # compare with review_content.py

The sheet's id is kept in data/sheet.json beside this file (ignored by git: this repo is public).
--rebuild rewrites all four tabs, so it refuses once anyone has written in a feedback column.
The sheet is created private to the Google account of the project's token; sharing it is Igor's.

Everything above publish() is pure (no network) and tested in tests/test_unstuck_review_sheet.py.
"""
import json
import math
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import review_content as C  # noqa: E402

TITLE = "Unstuck: review map"
SHEET_FILE = HERE / "data" / "sheet.json"
# The sheet shows PNG copies of the owl drawings, loaded from this public repo (review_owls.py makes them).
# Google shows a picture from another site only after an editor clicks "Allow access" on the sheet's
# banner, once per spreadsheet; until then IMAGE() answers #REF!, so each cell falls back to a link to
# the drawing the tool itself serves.
OWL_LIVE_URL = "https://programs.clearerthinking.org/unstuck/img/owl-{n}.svg"
OWL_IMAGE_URL = ("https://raw.githubusercontent.com/igormscaldini/growth-advisor-clearerthinking/main/"
                 "reports/unstuck_review_sheet_2026-12-26_src/owl/owl-{n}.png")

# The tool's palette, and the tints of the four kinds of box on the flow map.
DARK, CREAM, YELLOW, GREY = "#233b47", "#f9f1e3", "#fecb02", "#6f7f87"
TINT = {"screen": CREAM, "choice": "#dcecfe", "timer": "#fff1b8", "loop": "#eceff1"}
BAND, LINE, INPUT_HEAD = "#fdf9f1", "#b9c2c7", "#fff1b8"
FEEDBACK = ["Spencer's feedback", "Travis's feedback", "Igor's notes"]


def rgb(colour):
    """'#233b47' as the Sheets API's colour object."""
    return {"red": int(colour[1:3], 16) / 255, "green": int(colour[3:5], 16) / 255, "blue": int(colour[5:7], 16) / 255}


def cell(text="", *, bold=False, italic=False, size=10, bg=None, fg=DARK, h="LEFT", v="TOP", formula=None, bold_until=0):
    """One cell: its text (or formula) and its look. bold_until = bold only the first N characters."""
    out = {
        "userEnteredValue": {"formulaValue": formula} if formula else {"stringValue": text},
        "userEnteredFormat": {
            "textFormat": {"bold": bold, "italic": italic, "fontSize": size, "fontFamily": "Arial",
                           "foregroundColorStyle": {"rgbColor": rgb(fg)}},
            "horizontalAlignment": h, "verticalAlignment": v, "wrapStrategy": "WRAP",
        },
    }
    if bg:
        out["userEnteredFormat"]["backgroundColorStyle"] = {"rgbColor": rgb(bg)}
    if 0 < bold_until < len(text):
        out["textFormatRuns"] = [{"startIndex": 0, "format": {"bold": True}}, {"startIndex": bold_until, "format": {"bold": False}}]
    return out


def text_of(c):
    value = c.get("userEnteredValue", {})
    return value.get("stringValue") or value.get("formulaValue") or ""


def link(url, label):
    return '=HYPERLINK("{}","{}")'.format(url, label.replace('"', '""'))


def lines_needed(text, width_px, size=10):
    """How many lines the text takes in a box that wide (Arial: about 0.62 x the point size per character)."""
    per_line = max(1, int((width_px - 10) / (size * 0.62)))
    return sum(max(1, math.ceil(len(part) / per_line)) for part in text.split("\n"))


def box_height(text, width_px, size=10):
    return lines_needed(text, width_px, size) * round(size * 1.75) + 12


def head(labels, n_plain):
    """A header row: dark for the tool's own columns, yellow for the columns people write in."""
    return [cell(label, bold=True, bg=DARK if i < n_plain else YELLOW, fg="#ffffff" if i < n_plain else DARK, v="MIDDLE")
            for i, label in enumerate(labels)]


# ---- tab 1: start here ---------------------------------------------------------------------------
def start_tab(now):
    widths = [36, 250, 600, 290, 290]
    rows, merges = [], []

    def bar(title, comments=True):
        merges.append((len(rows), len(rows) + 1, 0, 3))
        ends = [cell(name, bold=True, bg=YELLOW, v="MIDDLE") for name in FEEDBACK[:2]] if comments else [cell(bg=DARK), cell(bg=DARK)]
        rows.append([cell(title, bold=True, size=11, bg=DARK, fg="#ffffff", v="MIDDLE"), {}, {}] + ends)

    def blank():
        rows.append([])

    merges.append((0, 1, 0, 5))
    rows.append([cell("Unstuck: review map", bold=True, size=18)])
    merges.append((1, 2, 0, 5))
    rows.append([cell(f"Updated {now}. It describes the live tool, screen by screen.", italic=True, fg=GREY)])
    blank()
    rows.append([{}, cell("The tool", bold=True), cell(formula=link(C.TOOL_URL, "programs.clearerthinking.org/unstuck"), fg="#0885f8")])
    rows.append([{}, cell("The tool with short timers", bold=True),
                 cell(formula=link(C.FAST_URL, "programs.clearerthinking.org/unstuck/?fast=1"), fg="#0885f8")])
    blank()

    bar("How to use this sheet", comments=False)
    for i, (topic, what) in enumerate(C.HOW_TO, 1):
        rows.append([cell(str(i), fg=GREY, h="RIGHT"), cell(topic, bold=True), cell(what)])
    blank()

    bar("New since your reviews")
    for i, (topic, what) in enumerate(C.WHATS_NEW, 1):
        rows.append([cell(str(i), fg=GREY, h="RIGHT"), cell(topic, bold=True), cell(what)])
    blank()

    bar("Done differently from what you suggested")
    for i, (point, now_is) in enumerate(C.DIFFERENT, 1):
        rows.append([cell(str(i), fg=GREY, h="RIGHT"), cell(point, bold=True), cell(now_is)])
    blank()

    bar("Anything else")
    rows.append([{}, cell("General comments", bold=True), cell("Anything that doesn't belong to one screen: the idea as a whole, the name, what would make it more useful.")])
    for _ in range(3):
        blank()
    return {"title": "Start here", "rows": rows, "widths": widths, "merges": merges, "heights": {0: 40},
            "gridlines": False, "frozen_rows": 0, "frozen_cols": 0, "boxes": []}


# ---- tab 2: the flow map -------------------------------------------------------------------------
FLOW_WIDTHS = [18, 205, 205, 205, 205, 205, 205, 34, 340]   # A (margin), B..G (one lane per cause), H, I (side)


def flow_tab():
    n_rows = max(row for row, *_ in C.FLOW) + 2
    grid = [[{} for _ in FLOW_WIDTHS] for _ in range(n_rows)]
    merges, boxes, heights = [], [], {}
    for row, c0, c1, kind, text in C.FLOW:
        width = sum(FLOW_WIDTHS[c0:c1 + 1])
        if kind == "title":
            made, tall = cell(text, bold=True, size=16, v="MIDDLE"), 40
        elif kind == "section":
            made, tall = cell(text, bold=True, size=11, bg=DARK, fg="#ffffff", v="MIDDLE"), 30
        elif kind == "arrow":
            made, tall = cell(text, size=12, fg=GREY, h="CENTER", v="MIDDLE"), 22
        elif kind == "note":
            made, tall = cell(text, italic=True, fg=GREY, h="CENTER", v="MIDDLE"), box_height(text, width)
        else:
            dot = text.find(" · ")
            newline = text.find("\n")
            # A numbered box: the number in bold, or its whole first line when it has several.
            until = (newline if newline > 0 else dot) if dot > 0 else 0
            made = cell(text, bold=(kind == "choice"), bg=TINT[kind], h="CENTER", v="MIDDLE", bold_until=until)
            tall = box_height(text, width) + (6 if kind == "choice" else 0)
            boxes.append((row, row + 1, c0, c1 + 1))
        grid[row][c0] = made
        if c1 > c0:
            merges.append((row, row + 1, c0, c1 + 1))
        heights[row] = max(heights.get(row, 0), tall)
    return {"title": "Flow map", "rows": grid, "widths": FLOW_WIDTHS, "merges": merges, "heights": heights,
            "gridlines": False, "frozen_rows": 0, "frozen_cols": 0, "boxes": boxes}


# ---- tab 3: every screen -------------------------------------------------------------------------
SCREEN_HEAD = ["#", "Part of the tool", "Screen", "What it says", "Choices, and the screen # each leads to", "When it shows"] + FEEDBACK
SCREEN_WIDTHS = [52, 150, 250, 520, 360, 250, 300, 300, 240]


def screens_tab():
    rows = [head(SCREEN_HEAD, 6)]
    parts = []
    for s in C.SCREENS:
        if s.part not in parts:
            parts.append(s.part)
        bg = BAND if parts.index(s.part) % 2 == 0 else None
        rows.append([cell(s.id, bold=True, bg=bg), cell(s.part, bg=bg), cell(C.shown(s.title), bold=True, bg=bg),
                     cell(C.shown(s.says), bg=bg), cell(C.choice_lines(s), bg=bg), cell(C.shown(s.when), bg=bg)])
    return {"title": "Every screen", "rows": rows, "widths": SCREEN_WIDTHS, "merges": [], "heights": {0: 34},
            "gridlines": True, "frozen_rows": 1, "frozen_cols": 3, "boxes": []}


# ---- tab 4: the owl ------------------------------------------------------------------------------
OWL_HEAD = ["Stage", "Drawing", "Name (not shown in the tool)", "Line under the drawing", "When it shows", "Changed on Dec 26"] + FEEDBACK
OWL_WIDTHS = [56, 150, 160, 300, 190, 280, 300, 300, 240]


def owl_formula(n):
    return '=IFERROR(IMAGE("{}"), HYPERLINK("{}", "See the drawing"))'.format(OWL_IMAGE_URL.format(n=n), OWL_LIVE_URL.format(n=n))


def owl_tab():
    rows = [head(OWL_HEAD, 6)]
    heights = {0: 34}
    for n, name, caption, when, changed in C.OWL_STAGES:
        heights[len(rows)] = 140
        rows.append([cell(str(n), bold=True, v="MIDDLE", h="CENTER"),
                     cell(formula=owl_formula(n), bg=CREAM, fg="#0885f8", h="CENTER", v="MIDDLE"),
                     cell(name, bold=True, v="MIDDLE"), cell(caption, v="MIDDLE"), cell(when, v="MIDDLE"), cell(changed, v="MIDDLE")])
    rows.append([])
    merges = [(len(rows), len(rows) + 1, 0, 6)]
    rows.append([cell("Good to know", bold=True, size=11, bg=DARK, fg="#ffffff", v="MIDDLE")])
    for note in C.OWL_NOTES:
        merges.append((len(rows), len(rows) + 1, 0, 6))
        heights[len(rows)] = box_height(note, sum(OWL_WIDTHS[:6]))
        rows.append([cell(note)])
    return {"title": "Owl stages", "rows": rows, "widths": OWL_WIDTHS, "merges": merges, "heights": heights,
            "gridlines": True, "frozen_rows": 1, "frozen_cols": 0, "boxes": []}


def tabs(now):
    return [start_tab(now), flow_tab(), screens_tab(), owl_tab()]


def feedback_ranges():
    """Where people write, as A1 ranges: a --rebuild refuses when any of these holds text."""
    return ["'Start here'!D:E", "'Every screen'!G2:I", "'Owl stages'!G2:I"]


# ---- the Sheets requests -------------------------------------------------------------------------
def tab_requests(tab, sheet_id):
    """Everything one tab needs, as batchUpdate requests: cells, merges, sizes, borders."""
    n_cols = len(tab["widths"])
    grid = {"sheetId": sheet_id}
    side = {"style": "SOLID", "colorStyle": {"rgbColor": rgb(LINE)}}
    out = [
        {"unmergeCells": {"range": grid}},
        {"updateCells": {"range": grid, "fields": "userEnteredValue,userEnteredFormat,textFormatRuns"}},   # wipe
        {"updateCells": {"start": {"sheetId": sheet_id, "rowIndex": 0, "columnIndex": 0},
                         "rows": [{"values": row} for row in tab["rows"]],
                         "fields": "userEnteredValue,userEnteredFormat,textFormatRuns"}},
        {"updateSheetProperties": {
            "properties": {"sheetId": sheet_id, "gridProperties": {
                "frozenRowCount": tab["frozen_rows"], "frozenColumnCount": tab["frozen_cols"], "hideGridlines": not tab["gridlines"]}},
            "fields": "gridProperties.frozenRowCount,gridProperties.frozenColumnCount,gridProperties.hideGridlines"}},
    ]
    for i, width in enumerate(tab["widths"]):
        out.append({"updateDimensionProperties": {
            "range": {"sheetId": sheet_id, "dimension": "COLUMNS", "startIndex": i, "endIndex": i + 1},
            "properties": {"pixelSize": width}, "fields": "pixelSize"}})
    for row, tall in sorted(tab["heights"].items()):
        out.append({"updateDimensionProperties": {
            "range": {"sheetId": sheet_id, "dimension": "ROWS", "startIndex": row, "endIndex": row + 1},
            "properties": {"pixelSize": tall}, "fields": "pixelSize"}})
    for r0, r1, c0, c1 in tab["merges"]:
        out.append({"mergeCells": {"mergeType": "MERGE_ALL", "range": {
            "sheetId": sheet_id, "startRowIndex": r0, "endRowIndex": r1, "startColumnIndex": c0, "endColumnIndex": c1}}})
    for r0, r1, c0, c1 in tab["boxes"]:
        out.append({"updateBorders": {"top": side, "bottom": side, "left": side, "right": side, "range": {
            "sheetId": sheet_id, "startRowIndex": r0, "endRowIndex": r1, "startColumnIndex": c0, "endColumnIndex": c1}}})
    assert all(len(row) <= n_cols for row in tab["rows"]), tab["title"]
    return out


def new_spreadsheet_body(all_tabs):
    return {"properties": {"title": TITLE, "locale": "en_US"},
            "sheets": [{"properties": {"title": tab["title"], "index": i, "gridProperties": {
                "rowCount": len(tab["rows"]) + 20, "columnCount": len(tab["widths"]) + 1}}} for i, tab in enumerate(all_tabs)]}


def plain(all_tabs):
    """{tab title: rows of text} as the builder would write them, with trailing blanks dropped (what values.get returns)."""
    out = {}
    for tab in all_tabs:
        rows = [[text_of(c) for c in row] for row in tab["rows"]]
        for row in rows:
            while row and row[-1] == "":
                row.pop()
        while rows and not rows[-1]:
            rows.pop()
        out[tab["title"]] = rows
    return out


# ---- network -------------------------------------------------------------------------------------
def service():
    sys.path.insert(0, str(HERE.parents[1]))
    from local_ipv4 import force_ipv4
    from sheets_client import get_client
    force_ipv4()   # Python's calls to Google hang on this Mac's IPv6 route
    return get_client()


def stored_id():
    return json.loads(SHEET_FILE.read_text())["spreadsheet_id"] if SHEET_FILE.exists() else None


def written_feedback(svc, spreadsheet_id):
    got = svc.spreadsheets().values().batchGet(spreadsheetId=spreadsheet_id, ranges=feedback_ranges()).execute()
    return sum(1 for block in got.get("valueRanges", []) for row in block.get("values", []) for value in row
               if value.strip() and value not in FEEDBACK)


def publish(rebuild=False):
    now = datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%Y-%m-%d %I:%M%p").lower()
    all_tabs = tabs(now)
    svc = service()
    spreadsheet_id = stored_id()
    if spreadsheet_id and not rebuild:
        raise SystemExit(f"The sheet exists already ({url(spreadsheet_id)}). Pass --rebuild to write it again.")
    if spreadsheet_id:
        found = written_feedback(svc, spreadsheet_id)
        if found:
            raise SystemExit(f"Not rebuilt: {found} feedback cell(s) hold text, and a rebuild rewrites every tab.")
        meta = svc.spreadsheets().get(spreadsheetId=spreadsheet_id, fields="sheets.properties").execute()
    else:
        meta = svc.spreadsheets().create(body=new_spreadsheet_body(all_tabs), fields="spreadsheetId,sheets.properties").execute()
        spreadsheet_id = meta["spreadsheetId"]
        SHEET_FILE.parent.mkdir(exist_ok=True)
        SHEET_FILE.write_text(json.dumps({"spreadsheet_id": spreadsheet_id, "created": now}, indent=1) + "\n")
    ids = {sh["properties"]["title"]: sh["properties"]["sheetId"] for sh in meta["sheets"]}
    requests = [request for tab in all_tabs for request in tab_requests(tab, ids[tab["title"]])]
    svc.spreadsheets().batchUpdate(spreadsheetId=spreadsheet_id, body={"requests": requests}).execute()
    return spreadsheet_id


def check():
    """Read the sheet back and compare every cell the builder writes with review_content.py. Returns the differences."""
    svc = service()
    spreadsheet_id = stored_id()
    wanted = plain(tabs("x"))
    got = svc.spreadsheets().values().batchGet(
        spreadsheetId=spreadsheet_id, ranges=[f"'{title}'" for title in wanted], valueRenderOption="FORMULA").execute()
    problems = []
    for title, block in zip(wanted, got["valueRanges"]):
        live = block.get("values", [])
        for r, row in enumerate(wanted[title]):
            for c, value in enumerate(row):
                seen = live[r][c] if r < len(live) and c < len(live[r]) else ""
                if title == "Start here" and r == 1:
                    continue   # the line with the time of the build
                if value and seen != value:
                    problems.append(f"{title} row {r + 1} column {c + 1}: sheet has {seen[:60]!r}, content has {value[:60]!r}")
    return problems, {title: len(rows) for title, rows in wanted.items()}


def url(spreadsheet_id):
    return f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/edit"


if __name__ == "__main__":
    if "--check" in sys.argv:
        problems, sizes = check()
        print("rows per tab:", sizes)
        print("\n".join(problems) if problems else "The sheet matches review_content.py.")
        sys.exit(1 if problems else 0)
    print(url(publish(rebuild="--rebuild" in sys.argv)))
