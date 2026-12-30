"""The survey Positly testers fill in after trying Unstuck (guidedtrack/Unstuck - tester survey.gt,
GuidedTrack program 39575). These tests read the source only: they pin what a careless edit would break
silently (the completion step, the join code, the two idea lists, the saved variable names)."""
import re
from pathlib import Path

from test_unstuck import adjacent_prose_lines, gt_lines, gt_options

ROOT = Path(__file__).resolve().parents[1]
SURVEY = (ROOT / "guidedtrack" / "Unstuck - tester survey.gt").read_text(encoding="utf-8")
LINES = gt_lines(SURVEY)
PICK_MANY = "*question: Here are some possible additions."
PICK_ONE = "*question: Which one of them would matter most to you?"


def saved_names(text):
    return [content.split(":", 1)[1].strip() for _, content in gt_lines(text) if content.startswith("*save:")]


def test_saved_names_helper_on_a_tiny_program():
    tiny = "*question: A\n\t*save: first\n-- *save: ignored\n*question: B\n\t*type: text\n\t*save: second"
    assert saved_names(tiny) == ["first", "second"]


def test_positly_completion_is_the_last_thing_in_the_program():
    """A participant who reaches Positly's completion step has every answer saved; anything after it
    would never be shown."""
    assert LINES[-1] == (0, "*program: EndOfActivityButton")
    assert sum(1 for _, content in LINES if content.startswith("*program:")) == 1


def test_every_answer_is_saved_under_its_own_name():
    names = saved_names(SURVEY)
    questions = [content for _, content in LINES if content.startswith("*question:")]
    # counted by hand from the source, section by section: 6 + 10 + 10 + 5, plus the countdown page,
    # which is a question that saves nothing
    assert len(names) == 31 and len(questions) == 32
    assert len(set(names)) == len(names)
    assert all(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name) for name in names)


def test_the_link_to_the_tool_carries_the_join_code_and_no_positly_id():
    """The same random code is saved here (testerCode) and reaches the tool as ?tester=..., so the two
    exports can be joined; the Positly participant id stays in this survey."""
    links = [content for _, content in LINES if content.startswith(">> toolLink =")]
    assert len(links) == 2
    assert all("tester={testerCode}" in link for link in links)
    assert all("participantID" not in link and "assignmentID" not in link for link in links)
    assert "?src=positly&" in links[0] and "?fast=1&src=qa&" in links[1]
    assert SURVEY.count('href="{toolLink}" target="_blank"') == 2  # the tool page and the page after the countdown


def test_the_wait_is_one_round_long_and_short_only_in_test_mode():
    assert (0, ">> toolWait = 10.minutes") in LINES
    assert (2, ">> toolWait = 5.seconds") in LINES


def test_the_continue_button_comes_only_after_the_countdown():
    """The end time is fixed before the page's restart point (its first *html), so a reload counts down
    what is left; the countdown question's single answer is hidden, so the page can only move on by itself."""
    ends = LINES.index((0, ">> toolWaitEnds = calendar::now + toolWait"))
    assert LINES[ends + 1] == (0, "*html")
    assert ".program_container .main ul.answers { display: none !important; }" in SURVEY
    countdown = LINES.index((1, "*countdown: toolWaitLeft"))
    assert LINES[countdown - 2][1].startswith("*question: A Continue button appears when the timer")
    assert gt_options(SURVEY, "*question: A Continue button appears when the timer") == ["Continue"]
    button = LINES.index((0, "*button: I've tried Unstuck. Continue"))
    assert button > countdown
    assert "*wait" not in SURVEY


def test_the_two_idea_lists_are_the_same():
    many = gt_options(SURVEY, PICK_MANY)
    one = gt_options(SURVEY, PICK_ONE)
    assert len(many) == 10 and len(set(many)) == 10
    assert one == many + ["None of them"]


def test_every_scale_a_question_uses_is_defined():
    used = {content.split(":", 1)[1].strip() for _, content in LINES if content.startswith("*answers:")}
    defined = {content[3:].split("=", 1)[0].strip() for _, content in LINES if content.startswith(">> ")}
    assert used and used <= defined


def test_tabs_only_no_else_and_no_em_dash():
    assert not [line for line in SURVEY.split("\n") if line.startswith(" ")]
    assert "*else" not in SURVEY and "!=" not in SURVEY and "\u2014" not in SURVEY


def test_a_blank_line_between_paragraphs():
    assert adjacent_prose_lines(SURVEY) == []
