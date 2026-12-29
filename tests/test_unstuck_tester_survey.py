"""The survey Positly testers fill in after trying Unstuck (guidedtrack/Unstuck - tester survey.gt,
GuidedTrack program 39575). These tests read the source only: they pin what a careless edit would break
silently (the completion step, the join code, the completion code that proves the tool was used, the two
idea lists, the saved variable names)."""
import re
from pathlib import Path

from test_unstuck import adjacent_prose_lines, block_under, gt_children, gt_lines, gt_options

ROOT = Path(__file__).resolve().parents[1]
SURVEY = (ROOT / "guidedtrack" / "Unstuck - tester survey.gt").read_text(encoding="utf-8")
LINES = gt_lines(SURVEY)
PICK_MANY = "*question: Here are some possible additions."
PICK_ONE = "*question: Which one of them would matter most to you?"
CODE_CALL = "*program: Unstuck - tester code"
CODE_QUESTION = "*question: Paste your completion code from Unstuck."


def saved_names(text):
    return [content.split(":", 1)[1].strip() for _, content in gt_lines(text) if content.startswith("*save:")]


def test_saved_names_helper_on_a_tiny_program():
    tiny = "*question: A\n\t*save: first\n-- *save: ignored\n*question: B\n\t*type: text\n\t*save: second"
    assert saved_names(tiny) == ["first", "second"]


def test_positly_completion_is_the_last_thing_in_the_program():
    """A participant who reaches Positly's completion step has every answer saved; anything after it
    would never be shown."""
    assert LINES[-1] == (0, "*program: EndOfActivityButton")
    # the only other program called is the one that holds the valid completion codes
    assert [content for _, content in LINES if content.startswith("*program:")] == [CODE_CALL, "*program: EndOfActivityButton"]


def test_every_answer_is_saved_under_its_own_name():
    names = saved_names(SURVEY)
    questions = [content for _, content in LINES if content.startswith("*question:")]
    # counted by hand from the source, section by section: 6 + 1 (the completion code) + 10 + 10 + 5, plus
    # two questions that save nothing: the countdown page and "That code doesn't match."
    assert len(names) == 32 and len(questions) == 34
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
    # the tool page, the page after the countdown and the page that asks for the completion code
    assert SURVEY.count('href="{toolLink}" target="_blank"') == 3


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


# ---------------------------------------------------------------- the completion code (Igor 2026-12-29)
def test_nobody_goes_on_without_a_valid_completion_code():
    """The code question sits between the Continue button and the first question about the session. What
    is pasted is trimmed and put in capitals, then looked up in the tool's own list (proofCodes, from the
    subprogram); anything else leads to one answer, which goes back to the question."""
    button = LINES.index((0, "*button: I've tried Unstuck. Continue"))
    label = LINES.index((0, "*label: askCode"))
    question = LINES.index((0, CODE_QUESTION))
    session = LINES.index((0, "*question: How many full 10-minute rounds did you finish?"))
    assert button < label < question < session
    assert "*type: text" in gt_children(SURVEY, CODE_QUESTION) and "*save: completionCode" in gt_children(SURVEY, CODE_QUESTION)
    assert "*blank" not in gt_children(SURVEY, CODE_QUESTION), "an empty answer is not accepted"
    check = [content for _, content in LINES[question + 1:session] if not content.startswith(("*tip", "*type", "*save"))]
    assert check[:7] == [CODE_CALL, ">> codeTyped = completionCode.clean", ">> codeTyped = codeTyped.uppercase",
                         ">> codeValid = 0", "*if: codeTyped in proofCodes", ">> codeValid = 1", "*if: codeValid = 0"]
    refused = block_under(SURVEY, "*if: codeValid = 0")
    assert refused[0] == "*question: That code doesn't match."
    assert gt_options(SURVEY, "*question: That code doesn't match.") == ["Try again"], "no way round the code"
    assert gt_children(SURVEY, "Try again") == [">> codeWrongTries = codeWrongTries + 1", "*goto: askCode"]
    assert block_under(SURVEY, "*if: not codeWrongTries") == [">> codeWrongTries = 0"]
    # everything from the check to the next question is inside the refusal: a valid code falls straight through
    after = LINES[LINES.index((0, "*if: codeValid = 0")) + 1:session]
    assert all(indent >= 1 or content.startswith("*progress") for indent, content in after)


def test_the_survey_keeps_no_list_of_codes_of_its_own():
    """One list, in the tool's subprogram: the tool picks from it and the survey checks against it."""
    assert "proofCodes = [" not in SURVEY and SURVEY.count("proofCodes") >= 1
    assert SURVEY.count(CODE_CALL) == 1
    assert LINES.index((0, CODE_CALL)) == LINES.index((0, CODE_QUESTION)) + 4, "called right after the question: a run that began before this section has the list too"
    assert not re.search(r">> tester\b", SURVEY), "the subprogram draws its card only for a run with a tester variable"


def test_the_tool_page_says_how_to_earn_the_code():
    todo = [content for _, content in LINES[LINES.index((0, "What to do:")):LINES.index((0, "*html"), LINES.index((0, "What to do:")))]]
    assert todo[1] == "*list" and len(todo) == 7, "five steps in one list"
    assert any(line.startswith("When Unstuck asks for one tiny step, press Suggest with AI at least once.") for line in todo)
    assert any(line.startswith("Copy the completion code Unstuck shows you, then come back to this tab.") for line in todo)
    assert any("once you've finished one full round and asked for one AI suggestion" in line for line in todo)

