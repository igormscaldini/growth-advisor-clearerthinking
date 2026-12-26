"""The Unstuck review spreadsheet (reports/unstuck_review_sheet_2026-12-26_src/): its content must
quote the tool as it is, every path must lead somewhere, and the builder's layout must hold together.
Nothing here touches Google."""
import html
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "reports" / "unstuck_review_sheet_2026-12-26_src"
sys.path.insert(0, str(SRC))
import review_sheet as B  # noqa: E402
import review_content as C  # noqa: E402
import review_owls as R  # noqa: E402

SOURCES = ["guidedtrack/Unstuck.gt", "guidedtrack/Unstuck - owl.gt", "guidedtrack/Unstuck - setup.gt",
           "unstuck/assets/host/community.js", "unstuck/assets/host/template.liquid"]
TOOL = html.unescape("\n".join((ROOT / f).read_text() for f in SOURCES))
ID = r"(?<![\w.])(\d+[A-F]?(?:\.\d+)?[ab]?|M\d?a?)(?![\w.])"


def quoted(text):
    """The "double-quoted" pieces of a sentence."""
    return re.findall(r'"([^"]+)"', text)


def without_note(label):
    """'Start a new task (when the task is finished)' -> 'Start a new task'."""
    return re.sub(r"\s*\([^)]*\)$", "", label).strip()


# ---- the content says what the tool says ---------------------------------------------------------
@pytest.mark.parametrize("screen", C.SCREENS, ids=lambda s: s.id)
def test_every_quoted_line_is_in_the_tool(screen):
    missing = [q for q in screen.quotes if q not in TOOL]
    assert not missing, missing


def test_owl_lines_and_names_are_the_tools():
    owl = (ROOT / "guidedtrack/Unstuck - owl.gt").read_text()
    assert [n for n, *_ in C.OWL_STAGES] == [1, 2, 3, 4, 5, 6, 7]
    for _n, name, caption, _when, _changed in C.OWL_STAGES:
        assert f'"{name}"' in owl and f'"{caption}"' in owl
    for n in range(1, 8):
        assert (ROOT / "unstuck" / "assets" / f"owl-{n}.svg").exists()


def test_quotes_in_the_first_tab_are_the_tools():
    lines = [what for _topic, what in C.WHATS_NEW] + [now for _point, now in C.DIFFERENT]
    for line in lines:
        for q in quoted(line):
            assert q in TOOL, q


def test_fast_mode_figures_match_the_program():
    program = (ROOT / "guidedtrack/Unstuck.gt").read_text()
    fast = program[program.index("*if: fast = 1\n\t>> timerLength"):][:200]
    assert ">> timerLength = 20.seconds" in fast and ">> stretchLength = 5.seconds" in fast and ">> breathLength = 3.seconds" in fast
    assert ">> aiDailyLimit = 100" in program and "*if: fast = 1\n\t>> aiDailyLimit = 3" in program
    walk = dict(C.HOW_TO)["A quick walk-through"]
    assert "20 seconds" in walk and "3 to 5 seconds" in walk and "3 a day" in walk
    assert "After 100 suggestions in a day" in next(s for s in C.SCREENS if s.id == "4a").says


def test_no_em_dashes_and_no_unfilled_placeholders():
    texts = [C.shown(t) for s in C.SCREENS for t in (s.title, s.says, s.when, C.choice_lines(s))]
    texts += [t for row in C.FLOW for t in (row[4],)] + [x for pair in C.WHATS_NEW + C.HOW_TO + C.DIFFERENT for x in pair]
    texts += C.OWL_NOTES + [str(x) for stage in C.OWL_STAGES for x in stage]
    for text in texts:
        assert "\u2014" not in text and "\u2013" not in text, text
        assert "{" not in text, text


def test_shown_fills_placeholders():
    assert C.shown("Task: {taskName}") == "Task: [your task]"
    assert C.shown("Time on this task: {taskMinutes} of {goalMinutes} minutes. {goalLeft} to go.") == "Time on this task: 20 of 60 minutes. 40 to go."
    assert C.shown("nothing to fill") == "nothing to fill"


# ---- every path leads somewhere ------------------------------------------------------------------
def test_ids_are_unique():
    assert len(C.IDS) == len(set(C.IDS)) == 40


def test_targets_reads_screen_numbers():
    assert C.targets("2") == ["2"]
    assert C.targets("9 on the first finished round of the day, otherwise 10") == ["9", "10"]
    assert C.targets("7a (the round doesn't count)") == ["7a"]
    assert C.targets("4 (or 1 when the task is finished)") == ["4", "1"]
    assert C.targets("a number, then M1") == ["M1"]
    assert C.targets("the screen the person was on") == []
    assert C.targets("3A.2") == ["3A.2"] and C.targets("screen 99") == []


def test_a_choice_that_names_a_number_names_a_real_screen():
    for s in C.SCREENS:
        assert s.choices, s.id
        for _label, where in s.choices:
            first = where.split()[0].rstrip(",")
            if re.fullmatch(ID, first):
                assert first in C.IDS, (s.id, where)


def test_every_screen_can_be_reached():
    """From the first screen and the More menu (which is on every screen); M2 is switched off."""
    leads = {s.id: {t for _label, where in s.choices for t in C.targets(where)} for s in C.SCREENS}
    seen, todo = set(), ["1", "M"]
    while todo:
        here = todo.pop()
        if here not in seen:
            seen.add(here)
            todo += leads[here]
    assert set(C.IDS) - seen == {"M2"}


def test_the_six_causes_are_the_lanes_of_the_map():
    causes = [label for label, _where in next(s for s in C.SCREENS if s.id == "2").choices]
    assert causes == C.LANES
    assert [where for _l, where in next(s for s in C.SCREENS if s.id == "2").choices] == ["3A.1", "3B.1", "3C.1", "3D.1", "3E.1", "3F.1"]


# ---- the flow map --------------------------------------------------------------------------------
def test_flow_map_names_every_screen():
    on_map = set(re.findall(ID, " ".join(text for *_rest, text in C.FLOW)))
    assert set(C.IDS) <= on_map, set(C.IDS) - on_map


def test_flow_boxes_stay_in_their_columns_and_never_overlap():
    taken = {}
    for row, c0, c1, kind, text in C.FLOW:
        assert 1 <= c0 <= c1 <= 8 and kind in ("title", "section", "arrow", "note", "screen", "choice", "timer", "loop")
        for c in range(c0, c1 + 1):
            assert (row, c) not in taken, (row, c, text, taken.get((row, c)))
            taken[(row, c)] = text


def test_flow_choices_are_real_answers():
    answers = {without_note(label) for s in C.SCREENS for label, _where in s.choices}
    for row, _c0, _c1, kind, text in C.FLOW:
        if kind == "choice" and row != 1:       # row 1 is the legend
            assert without_note(text) in answers, text


def test_flow_numbered_boxes_carry_the_screens_wording():
    """A box that quotes the tool quotes it exactly (with the program's placeholders filled in, as the sheet shows them)."""
    filled = C.shown(TOOL)
    for *_rest, kind, text in C.FLOW:
        if kind in ("screen", "timer", "loop"):
            for q in quoted(text):
                assert q in TOOL or q in filled, q


# ---- the builder ---------------------------------------------------------------------------------
def test_rgb():
    assert B.rgb("#ffffff") == {"red": 1.0, "green": 1.0, "blue": 1.0}
    assert B.rgb("#000000") == {"red": 0.0, "green": 0.0, "blue": 0.0}
    assert B.rgb("#ff8000")["green"] == pytest.approx(128 / 255)


def test_lines_and_box_height_by_hand():
    # 110 px wide at 10 pt: (110 - 10) / 6.2 = 16 characters a line; a line is 18 px, plus 12 px of padding.
    assert B.lines_needed("a" * 16, 110) == 1
    assert B.lines_needed("a" * 17, 110) == 2
    assert B.lines_needed("one\ntwo", 110) == 2
    assert B.lines_needed("", 110) == 1
    assert B.box_height("a" * 17, 110) == 2 * 18 + 12
    assert B.box_height("a" * 16, 110) == 18 + 12


def test_cell_text_formula_and_partial_bold():
    plain = B.cell("hello")
    assert plain["userEnteredValue"] == {"stringValue": "hello"} and "textFormatRuns" not in plain
    assert B.cell(formula="=A1")["userEnteredValue"] == {"formulaValue": "=A1"}
    part = B.cell("3A.1 · text", bold_until=4)
    assert [run["startIndex"] for run in part["textFormatRuns"]] == [0, 4]
    assert "textFormatRuns" not in B.cell("short", bold_until=5)
    assert B.text_of(plain) == "hello" and B.text_of({}) == ""


def test_link_escapes_quotes():
    assert B.link("https://x.org", 'say "hi"') == '=HYPERLINK("https://x.org","say ""hi""")'


@pytest.fixture(scope="module")
def tabs():
    return B.tabs("2026-12-26 10:00am")


def test_four_tabs_in_order(tabs):
    assert [t["title"] for t in tabs] == ["Start here", "Flow map", "Every screen", "Owl stages"]


def test_rows_fit_their_columns_and_merges_do_not_overlap(tabs):
    for tab in tabs:
        taken = set()
        assert all(len(row) <= len(tab["widths"]) for row in tab["rows"]), tab["title"]
        for r0, r1, c0, c1 in tab["merges"]:
            assert 0 <= r0 < r1 <= len(tab["rows"]) and 0 <= c0 < c1 <= len(tab["widths"]), (tab["title"], r0, c0)
            cells = {(r, c) for r in range(r0, r1) for c in range(c0, c1)}
            assert not cells & taken, (tab["title"], r0, c0)
            taken |= cells
            # only the first cell of a merge holds text
            assert all(B.text_of(tab["rows"][r][c]) == "" for r, c in cells - {(r0, c0)} if c < len(tab["rows"][r]))


def test_every_screen_tab_has_one_row_per_screen_and_empty_feedback_columns(tabs):
    screens = tabs[2]
    assert [B.text_of(c) for c in screens["rows"][0]] == B.SCREEN_HEAD and B.SCREEN_HEAD[-3:] == B.FEEDBACK
    assert [B.text_of(row[0]) for row in screens["rows"][1:]] == C.IDS
    assert all(len(row) == 6 for row in screens["rows"][1:])      # the three feedback columns are left alone
    assert screens["frozen_rows"] == 1


def test_feedback_ranges_are_the_feedback_columns(tabs):
    assert B.feedback_ranges() == ["'Start here'!D:E", "'Every screen'!G2:I", "'Owl stages'!G2:I"]
    for row in tabs[0]["rows"]:
        for c, made in enumerate(row):
            assert (B.text_of(made) in B.FEEDBACK) == (c in (3, 4) and B.text_of(made) != ""), B.text_of(made)
    assert B.OWL_HEAD[6:] == B.FEEDBACK and B.SCREEN_HEAD[6:] == B.FEEDBACK


def test_first_tab_lists_what_is_new_and_what_differs(tabs):
    text = "\n".join(B.text_of(c) for row in tabs[0]["rows"] for c in row)
    for topic, what in C.WHATS_NEW + C.HOW_TO + C.DIFFERENT:
        assert topic in text and what in text
    assert "2026-12-26 10:00am" in text and C.TOOL_URL in text and C.FAST_URL in text


def test_flow_tab_heights_fit_the_text(tabs):
    flow = tabs[1]
    for row, c0, c1, kind, text in C.FLOW:
        if kind in ("screen", "choice", "timer", "loop"):
            assert flow["heights"][row] >= B.box_height(text, sum(B.FLOW_WIDTHS[c0:c1 + 1]))
    assert len(flow["boxes"]) == sum(1 for *_r, kind, _t in C.FLOW if kind in ("screen", "choice", "timer", "loop"))


def test_owl_tab_shows_the_seven_committed_pictures(tabs):
    formulas = [B.text_of(row[1]) for row in tabs[3]["rows"][1:8]]
    for n, formula in enumerate(formulas, 1):
        assert formula == B.owl_formula(n)
        # the picture from this repo, and until Google is allowed to load it, a link to the tool's own drawing
        assert f'IMAGE("https://raw.githubusercontent.com/igormscaldini/growth-advisor-clearerthinking/main/reports/{SRC.name}/owl/owl-{n}.png")' in formula
        assert f'HYPERLINK("https://programs.clearerthinking.org/unstuck/img/owl-{n}.svg", "See the drawing")' in formula
        assert (SRC / "owl" / f"owl-{n}.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_plain_is_what_a_read_back_returns(tabs):
    made = B.plain(tabs)
    assert list(made) == ["Start here", "Flow map", "Every screen", "Owl stages"]
    assert made["Every screen"][1][0] == "1" and made["Every screen"][1][2] == "What are you procrastinating on?"
    assert all(row == [] or row[-1] != "" for rows in made.values() for row in rows)


def test_requests_cover_cells_sizes_merges_and_boxes(tabs):
    flow = tabs[1]
    requests = B.tab_requests(flow, 7)
    kinds = [next(iter(r)) for r in requests]
    assert kinds[:2] == ["unmergeCells", "updateCells"]
    assert kinds.count("mergeCells") == len(flow["merges"]) and kinds.count("updateBorders") == len(flow["boxes"])
    assert kinds.count("updateDimensionProperties") == len(flow["widths"]) + len(flow["heights"])
    body = B.new_spreadsheet_body(tabs)
    assert body["properties"]["title"] == "Unstuck: review map" and len(body["sheets"]) == 4


def test_the_sheet_id_stays_out_of_git():
    assert B.SHEET_FILE.parent.name == "data"      # data/ is ignored: the repo is public


# ---- the owl pictures ----------------------------------------------------------------------------
def test_short_when():
    assert R.short_when("At the start") == "Start"
    assert R.short_when("After 1 finished round") == "1 round"
    assert R.short_when("After 6 finished rounds") == "6 rounds"
    assert [R.short_when(when) for _n, _name, _c, when, _ch in C.OWL_STAGES] == ["Start", "1 round", "2 rounds", "3 rounds", "4 rounds", "5 rounds", "6 rounds"]


def test_strip_shows_seven_named_stages():
    page = R.strip_html()
    assert page.count('<div class="card">') == 7
    for n, name, *_ in C.OWL_STAGES:
        assert f"<b>{n}. {name}</b>" in page and f"owl-{n}.svg" in page
