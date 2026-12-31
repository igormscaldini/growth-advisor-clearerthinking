"""Guards the Unstuck GuidedTrack program (guidedtrack/Unstuck.gt + guidedtrack/Unstuck - owl.gt).

Since 2026-11-30 the GuidedTrack version is the only one (Igor retired the web prototype in
unstuck/index.html; it stays in the repo as history and is no longer tested). The checks here
are for mistakes that either do not compile or fail silently (found while building it:
*service inside *click, {variables} next to <style>, the audio file extension, back arrows
onto countdown pages), plus the copy decisions from Spencer's, Travis's and the workshop
reviews, and the proxy's own Node tests. Since 2026-12-24 also: Track your progress (time on the task
and an optional goal), no scoreboard, and a blank line between paragraphs.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GT_MAIN = (ROOT / "guidedtrack" / "Unstuck.gt").read_text(encoding="utf-8")
GT_OWL = (ROOT / "guidedtrack" / "Unstuck - owl.gt").read_text(encoding="utf-8")
GT_SETUP = (ROOT / "guidedtrack" / "Unstuck - setup.gt").read_text()
GT_PROOF = (ROOT / "guidedtrack" / "Unstuck - tester code.gt").read_text(encoding="utf-8")
GT_FILES = {"Unstuck.gt": GT_MAIN, "Unstuck - owl.gt": GT_OWL, "Unstuck - setup.gt": GT_SETUP,
            "Unstuck - tester code.gt": GT_PROOF}
NODE = shutil.which("node")
IMG = "https://programs.clearerthinking.org/unstuck/img/"
CALENDAR_API = "https://programs.clearerthinking.org/api/program-helpers/unstuck-calendar"


ANCHOR = '<div class="ut-anchor"></div>'  # a page that needs *back: no to work starts with this marker
NAV_HIDE = ".program_container .navigation_container { display: none !important; }"  # hides the bar; the page's More menu reads it


# ---------- helpers ----------
def gt_lines(text):
    """(indent, content) for every line that is neither blank nor a comment."""
    out = []
    for raw in text.split("\n"):
        content = raw.strip()
        if content and not content.startswith("--"):
            out.append((len(raw) - len(raw.lstrip("\t")), content))
    return out


def gt_children(text, parent_starts_with):
    """Contents of the lines indented exactly one level under the first matching line."""
    lines = gt_lines(text)
    for i, (indent, content) in enumerate(lines):
        if content.startswith(parent_starts_with):
            kids = []
            for child_indent, child in lines[i + 1:]:
                if child_indent <= indent:
                    break
                if child_indent == indent + 1:
                    kids.append(child)
            return kids
    raise AssertionError(f"no line starts with {parent_starts_with!r}")


def gt_options(text, question_starts_with):
    """Answer options of a question: its direct children that are not keywords or code."""
    return [k for k in gt_children(text, question_starts_with) if not k.startswith(("*", ">>"))]


def gt_collection(text, name):
    body = re.search(r">> %s = \[(.*)\]" % re.escape(name), text).group(1)
    return re.findall(r'"([^"]*)"', body)


def block_under(text, parent_starts_with):
    """Every non-comment line nested (at any depth) under the first line that starts with the prefix."""
    lines = gt_lines(text)
    for i, (indent, content) in enumerate(lines):
        if content.startswith(parent_starts_with):
            out = []
            for child_indent, child in lines[i + 1:]:
                if child_indent <= indent:
                    break
                out.append(child)
            return out
    raise AssertionError(f"no line starts with {parent_starts_with!r}")


def section(text, start_marker, end_marker):
    return text[text.index(start_marker):text.index(end_marker, text.index(start_marker))]


def html_blocks(text):
    """The raw body of every *html block."""
    raw = text.split("\n")
    blocks = []
    for i, line in enumerate(raw):
        if line.strip() == "*html":
            indent = len(line) - len(line.lstrip("\t"))
            body = []
            for nxt in raw[i + 1:]:
                if nxt.strip() and (len(nxt) - len(nxt.lstrip("\t"))) <= indent:
                    break
                body.append(nxt)
            blocks.append("\n".join(body))
    return blocks


def adjacent_prose_lines(text):
    """Pairs of text lines written one directly under the other, at the same indent with nothing between
    them. GuidedTrack shows such a pair as ONE paragraph (a <br> between the lines); a blank line between
    them makes two. Keyword lines, code, comments, *html bodies, answer options, navigation labels and the
    items of a *list (bullets) are not prose."""
    pairs = []
    html_indent = None
    parents = []  # (indent, content) of the lines this one is nested under
    above = None  # (indent, content) of the prose line directly above, if any
    for line in text.split("\n"):
        content = line.strip()
        indent = len(line) - len(line.lstrip("\t"))
        if not content:
            above = None
            continue
        if html_indent is not None:
            if indent > html_indent:
                above = None
                continue
            html_indent = None
        if content.startswith("--"):
            continue  # GuidedTrack ignores comments, so one between two text lines separates nothing
        while parents and parents[-1][0] >= indent:
            parents.pop()
        parent = parents[-1][1] if parents else ""
        parents.append((indent, content))
        if content == "*html":
            html_indent = indent
        prose = not content.startswith(("*", ">>")) and not parent.startswith(("*question", "*navigation", "*list"))
        if prose and above and above[0] == indent:
            pairs.append((above[1], content))
        above = (indent, content) if prose else None
    return pairs


# ---------- helper self-checks on hand-made input ----------
def test_helpers_on_a_tiny_program():
    tiny = "*question: Pick\n\t*tip: a tip\n\tOne\n\t\t>> x = 1\n\tTwo\n-- note\n*html\n\t<p>{x}</p>\nAfter"
    assert gt_lines(tiny)[0] == (0, "*question: Pick")
    assert (2, ">> x = 1") in gt_lines(tiny)
    assert all(not content.startswith("--") for _, content in gt_lines(tiny))
    assert gt_options(tiny, "*question: Pick") == ["One", "Two"]
    assert html_blocks(tiny) == ["\t<p>{x}</p>"]
    assert gt_collection('>> things = ["a", "b c"]', "things") == ["a", "b c"]


def test_adjacent_prose_helper_on_a_tiny_program():
    """Worked out by hand: A and B touch, D and E touch (even with a comment between them); the blank line
    frees C, and answer options, navigation labels, list items and *html lines never count."""
    tiny = ("A\nB\n\nC\n*question: Q\n\tOne\n\tTwo\n*html\n\t<p>x</p>\n\t<p>y</p>\n"
            "*if: x\n\tD\n-- note\n\tE\n\n\tF\n*navigation\n\tFirst\n\tSecond\nG\n>> x = 1\nH\n"
            "*list\n\tBullet one\n\tBullet two\nI\nJ")
    assert adjacent_prose_lines(tiny) == [("A", "B"), ("D", "E"), ("I", "J")]


# ---------- GuidedTrack source ----------
@pytest.mark.parametrize("name", GT_FILES)
def test_gt_indentation_is_tabs_only_and_prose_has_no_em_dashes(name):
    text = GT_FILES[name]
    assert not [l for l in text.split("\n") if l.startswith(" ")], "GuidedTrack blocks are tab-indented"
    assert "—" not in text


def test_every_goto_points_at_exactly_one_label():
    labels = re.findall(r"^\t*\*label: (\w+)$", GT_MAIN, flags=re.M)
    gotos = set(re.findall(r"^\t*\*goto: (\w+)$", GT_MAIN, flags=re.M))
    assert len(labels) == len(set(labels)), "duplicate label"
    assert gotos and gotos <= set(labels)


def test_service_is_never_inside_a_click_block():
    """*service under *click fails with 'Could not compile' (verified on guidedtrack.com)."""
    stack, found = [], 0
    for indent, content in gt_lines(GT_MAIN):
        while stack and stack[-1][0] >= indent:
            stack.pop()
        if content.startswith("*service"):
            found += 1
            assert not any(parent.startswith("*click") for _, parent in stack)
        stack.append((indent, content))
    assert found >= 1


@pytest.mark.parametrize("name", GT_FILES)
def test_html_blocks_with_a_style_tag_use_no_variables(name):
    """GuidedTrack leaves {variables} unfilled in an *html block that also holds <style>."""
    for block in html_blocks(GT_FILES[name]):
        if "<style" in block:
            outside_css = re.sub(r"<style.*?</style>", "", block, flags=re.S)
            assert "{" not in outside_css, outside_css.strip()[:120]


def test_chime_is_an_mp3():
    """*audio rewrites the extension and requests only .mp3 and .ogg."""
    url = re.search(r"^\t*\*audio: (\S+)$", GT_MAIN, flags=re.M).group(1)
    assert url == "https://programs.clearerthinking.org/unstuck/chime.mp3"


def test_owl_subprogram_covers_all_seven_stages():
    for name in ("owlLabels", "owlCaptions", "owlDotRows"):
        assert len(gt_collection(GT_OWL, name)) == 7, name
    assert [row.count("●") for row in gt_collection(GT_OWL, "owlDotRows")] == [1, 2, 3, 4, 5, 6, 7]
    for stage in range(7):
        assert f".uo.s{stage} " in GT_OWL, f"no CSS for stage {stage}"
        assert f"{IMG}owl-{stage + 1}.svg" in GT_OWL
    assert 'class="uo s{owlStage}"' in GT_OWL
    # the original prototype's drawings: one 200x200 square each, the owl grows inside it
    for n in range(1, 8):
        svg = (ROOT / "unstuck" / "assets" / f"owl-{n}.svg").read_text()
        assert 'viewBox="0 0 200 200"' in svg
    assert len({(ROOT / "unstuck" / "assets" / f"owl-{n}.svg").read_text() for n in range(1, 8)}) == 7


def test_illustrations_exist_and_the_cause_icons_follow_the_answer_order():
    """The team repo serves unstuck/assets/*.svg at /unstuck/img/ (unstuck/sync_host.sh); the
    cause page keys its icons by answer position, so that order is the answer order."""
    assets = ROOT / "unstuck" / "assets"
    for n in range(1, 8):
        assert (assets / f"owl-{n}.svg").exists()
    icons = ["anxiety", "motivation", "fatigue", "distraction", "uncertain", "unsure"]
    for key in icons:
        assert (assets / f"cause-{key}.svg").exists()
    gt_icons = re.findall(r"nth-child\((\d)\)::before \{ background-image: url\([^)]*cause-(\w+)\.svg", GT_MAIN)
    assert [k for _, k in gt_icons] == icons
    assert [int(n) for n, _ in gt_icons] == list(range(1, 7))
    answers = gt_options(GT_MAIN, "*question: What's keeping you stuck right now?")
    assert answers == ["Anxiety", "Low motivation", "Tiredness", "Difficulty focusing",
                       "Don't know where to start", "Not sure"]  # "Maybe this isn't procrastination" removed, Igor 2026-11-30
    assert re.findall(r'>> cause = "(\w+)"', "\n".join(block_under(GT_MAIN, "*question: What's keeping you stuck right now?"))) == \
        ["fear", "motivation", "fatigue", "distraction", "uncertain", "unsure"]


# Review 2026-11-11, back arrow: GuidedTrack's back arrow does not cancel a running countdown,
# so the question shown just before every countdown page (and the timer itself) has *back: no.
QUESTIONS_BEFORE_A_COUNTDOWN = [
    "*question: {fearReflection}",                       # -> inhale
    "*question: Take one deep inhale",                   # inhale -> the step (no way back onto it)
    "*question: Which quick resets will you do?",        # tiredness choice -> first picked timer
    "*question: Stretch for 60 seconds",                 # stretch -> jumping jacks / breathing
    "*question: Do jumping jacks",                       # jumping jacks -> breathing / checklist
    "*question: Sit down and do energetic breathing",    # breathing -> checklist
    "*question: You can start on the task even though",  # -> timer
    "*question: What would you like to do?",             # -> timer
    "*question: Ready to start?",                        # -> timer
    "*question: Go do it.",                              # timer -> time's up options
    "*question: Time's up. How did it go?",              # options -> round done
]


@pytest.mark.parametrize("question", QUESTIONS_BEFORE_A_COUNTDOWN)
def test_no_back_arrow_onto_or_out_of_a_countdown_page(question):
    assert "*back: no" in gt_children(GT_MAIN, question), question


def test_every_countdown_question_is_in_the_protected_list():
    countdowns = [c for c in QUESTIONS_BEFORE_A_COUNTDOWN if any(
        k.startswith("*countdown") for k in gt_children(GT_MAIN, c))]
    in_code = sum(1 for _, c in gt_lines(GT_MAIN) if c.startswith("*countdown:"))
    assert len(countdowns) == in_code == 5


def test_pages_with_a_back_setting_start_with_content():
    """The per-question back setting is looked up under the page's restart node but stored
    under its first content node; a page that starts with *if/*program needs the marker."""
    after_cause = section(GT_MAIN, '>> cause = "unsure"', '*if: causeCard = "unsure"')
    assert 'class="ut-anchor"' in after_cause
    confirm = section(GT_MAIN, "*label: confirmStep", "*program: Unstuck - owl")
    assert 'class="ut-anchor"' in confirm
    tiredness = section(GT_MAIN, "*save: fatigueActivities", "*if: pickedStretch > 0")
    assert tiredness.index('class="ut-anchor"') < tiredness.index(">> pickedStretch = fatigueActivities")
    # the page after the "Not sure" picker (it can be the tiredness choice) starts with content
    after_picker = section(GT_MAIN, '>> cause = "unsure"\n\n', '*if: cause = "uncertain"')
    assert 'class="ut-anchor"' in after_picker
    for timer_block in ("*if: pickedJacks > 0", "*if: pickedBreathing > 0"):
        before = GT_MAIN[:GT_MAIN.index(timer_block)].rstrip().splitlines()[-1].strip()
        assert before == '<div class="ut-anchor"></div>', timer_block
    timer = section(GT_MAIN, ">> roundPending = 1", "*question: Go do it.")
    assert timer.index('class="ut-anchor"') < timer.index("*program: Unstuck - owl")
    # going back from the reminder re-runs the round-done page from its top, so planKind is
    # reset only once per round (round credit, hatch), never on that page
    plan = section(GT_MAIN, "-- PLAN THE NEXT ROUND", "*question: When will you use Unstuck next?")
    assert '>> planKind = "none"' not in plan.split("------\n")[-1]
    assert '>> planKind = "none"' in block_under(GT_MAIN, "*if: roundPending = 1")
    assert '>> planKind = "none"' in section(GT_MAIN, "*label: hatchOwl", "*goto: roundDone")


def test_a_round_is_credited_once():
    timer = section(GT_MAIN, ">> owlMessages.shuffle", "*question: Go do it.")
    # set before the page's restart point (the marker), so a revisit or reload skips it
    assert timer.index(">> roundPending = 1") < timer.index('class="ut-anchor"')
    credit = block_under(GT_MAIN, "*if: roundPending = 1")
    for line in (">> roundPending = 0", ">> stepsDone.add(action)", ">> owlStage = owlStage + 1"):
        assert line in credit, line
    assert GT_MAIN.count(">> stepsDone.add(action)") == 1
    timer_q = block_under(GT_MAIN, "*question: Time's up. How did it go?")
    i = timer_q.index("Pick a different step")
    assert timer_q[i + 1:i + 4] == ['>> resumeAt = "step"', ">> roundPending = 0", "*goto: askAction"]


def test_task_finished_resets_every_round():
    timer = section(GT_MAIN, ">> owlMessages.shuffle", "*question: Go do it.")
    assert ">> taskFinished = 0" in timer
    assert ">> taskFinished = 0" in gt_children(GT_MAIN, "I've finished this step")


def test_a_new_task_resets_only_after_it_is_entered():
    """So 'Start a different task' then the back arrow keeps the previous task's steps."""
    task_q = GT_MAIN.index("*save: taskName")
    reset = GT_MAIN.index(">> stepsDone = []", GT_MAIN.index("*label: newTask"))
    assert GT_MAIN.index("*label: newTask") < task_q < reset < GT_MAIN.index("*label: pickCause")
    fresh = section(GT_MAIN, "*save: taskName", "*label: pickCause")
    for line in (">> stuckCount = 0", '>> nextNote = ""'):
        assert line in fresh


def test_ai_request_runs_once_per_click_and_is_capped():
    click = block_under(GT_MAIN, "*click")
    assert click == [">> aiRequested = 1", ">> aiPrevDefault = actionDefault", "*goto: aiSuggest"]
    ai = section(GT_MAIN, "*label: aiSuggest", "*goto: askAction\n")
    assert ai.splitlines()[1].strip() == "*header: Suggest with AI", "the page must start with content"
    guarded = block_under(GT_MAIN, "*if: aiRequested = 1")
    assert any(l.startswith("*service: unstuckSuggest") for l in guarded)
    assert guarded[0] == ">> aiRequested = 0"
    assert "*if: aiCallsToday >= aiDailyLimit" in guarded
    assert '*send: {"task" -> taskName, "previousActions" -> stepsDone, "shownSuggestions" -> aiShown, "stuckNote" -> stuckNote, "clientId" -> aiClientId}' in guarded
    assert re.search(r"^>> aiEnabled = 1$", GT_MAIN, flags=re.M)
    assert "*if: aiAvailable = 1\n\t*component" in GT_MAIN
    # the button (and every mention of it) goes away once the day's cap is used
    assert GT_MAIN.count("*if: aiEnabled = 1 and aiCallsToday < aiDailyLimit") == 2
    for mention in ("or use Suggest with AI on the next screen and judge", 'or use Suggest with AI on the next screen."'):
        i = GT_MAIN.index(mention)
        assert GT_MAIN.rfind("*if: aiAvailable = 1", 0, i) > GT_MAIN.rfind("*if: not (aiAvailable = 1)", 0, i)
    assert GT_MAIN.count("Suggest with AI on the next screen") == 2, "no mention outside those two guarded ones"
    # and the step page says why the button is gone (path walk 2026-12-24: it vanished without a word)
    step_page = section(GT_MAIN, "*label: askAction", "*question: {actionQuestion}")
    assert "*if: aiEnabled = 1 and aiCallsToday >= aiDailyLimit\n\tYou've used today's AI suggestions." in step_page


def test_a_second_ai_suggestion_is_told_what_was_already_shown():
    """Path walk 2026-12-24: asking again mostly returned the first suggestion in other words. The program
    keeps the suggestions shown for the step being chosen and sends them; the list starts again with each
    step, each task and a Reset. It is created where it is used, because a run that began before it
    existed never re-runs the top of the program."""
    guarded = block_under(GT_MAIN, "*if: aiRequested = 1")
    assert guarded.index("*if: not aiShown") < guarded.index("*service: unstuckSuggest")
    assert guarded[guarded.index("*if: not aiShown") + 1] == ">> aiShown = []"
    success = guarded[guarded.index("*success"):guarded.index("*error")]
    assert success == ["*success", ">> aiSuggestion = it[\"suggestion\"]", ">> aiShown.add(aiSuggestion)", ">> aiState = 1"]
    assert GT_MAIN.count("*if: not aiShown") == 1
    assert ">> aiShown = []" in section(GT_MAIN, "*save: action\n", "*goto: confirmStep"), "a saved step starts the list again"
    new_task = GT_MAIN[GT_MAIN.index("*save: taskName\n"):]
    assert ">> aiShown = []" in new_task[:new_task.index("\n---")], "a new task starts the list again"
    assert ">> aiShown = []" in gt_children(GT_MAIN, "Yes, reset everything")
    # the server reads the same field name
    api = (API_DIR / "api" / "suggest.js").read_text()
    assert "textList(body.shownSuggestions, MAX_SHOWN_ITEMS)" in api


def test_declining_the_ai_never_empties_the_step_box():
    """Persona test 2026-11-30: "I'll write my own", an error or the cap used to wipe a saved next step."""
    assert gt_children(GT_MAIN, "I'll write my own") == [">> actionDefault = aiPrevDefault", ">> proofAi = 1"]
    for state in ("*if: aiState = 2", "*if: aiState = 3"):
        assert block_under(GT_MAIN, state)[0] == ">> actionDefault = aiPrevDefault", state
    assert ">> nextNote = \"\"" not in gt_children(GT_MAIN, "Use that step now")
    after_save = section(GT_MAIN, "*save: action\n", "*goto: confirmStep")
    assert '>> nextNote = ""' in after_save and '>> actionDefault = ""' in after_save


def test_ai_errors_are_readable():
    assert "{aiError" not in GT_MAIN and ">> aiError = it" not in GT_MAIN
    for m in (
        "Lots of AI suggestions were asked for in a short time, so they are paused for now. Try again later, or just describe the step yourself.",
        "AI suggestions are switched off right now. Describe the step yourself, it works just as well.",
        "The AI can't work with this task description (it may be too long). Describe the step yourself, or start a new task with a shorter description.",
        "Couldn't get a suggestion right now. Try again, or just describe it yourself.",
    ):
        assert m in GT_MAIN, m


def test_ai_suggestion_prefills_an_editable_step():
    assert "*default: actionDefault" in gt_children(GT_MAIN, "*question: {actionQuestion}")
    assert ">> actionDefault = aiSuggestion" in gt_children(GT_MAIN, "Use this step")


@pytest.mark.parametrize("name", GT_FILES)
def test_typed_and_ai_text_never_goes_inside_html(name):
    """*html is not escaped, so text that looks like a tag would vanish. Typed text may only
    appear in *html once it went through .encode("URL") (the calendar links)."""
    for block in html_blocks(GT_FILES[name]):
        for var in ("{taskName}", "{action}", "{fearFeeling}", "{aiSuggestion}", "{doneStep}",
                    "{nextNote}", "{stuckNote}"):
            assert var not in block, (var, block.strip()[:80])


def test_owl_count_resets_by_date_in_the_subprogram_only():
    assert "*if: not (owlsDate = owlToday)" in GT_OWL
    assert ">> owlsGrownToday = 0" in block_under(GT_OWL, "*if: not (owlsDate = owlToday)")
    assert "owlsDate = todayDate" not in GT_MAIN, "one place resets the daily owl count"
    assert ">> owlFullDate = calendar::date" in GT_MAIN


def test_fast_mode_shortens_every_timer():
    for name in ("timerLength", "stretchLength", "breathLength", "inhaleLength", "jacksLength"):
        assert len(re.findall(r">> %s = \d+\.(?:seconds|minutes)" % name, GT_MAIN)) == 2, name
        assert f"calendar::now + {name}" in GT_MAIN, "the length feeds an end time, so a reload keeps the clock"
    assert ">> timerEnds = calendar::now + timerLength" in GT_MAIN


COUNTDOWN_LANDINGS = {"round": "timeUp", "stretch": "afterStretch", "jacks": "afterJacks",
                      "breathing": "afterBreathing", "inhale": "askAction"}
# where the flow goes when the program is run from its top after a countdown was recovered
LATER_LANDINGS = {"roundDone": "roundDone", "step": "askAction"}


def countdown_markers(text):
    """For every *countdown of a program, the resumeAt value set last before it (None if none is
    set between the previous question and this one)."""
    markers, last = [], None
    for line in text.splitlines():
        stripped = line.strip()
        m = re.match(r'>> resumeAt = "(\w+)"$', stripped)
        if m:
            last = m.group(1)
        elif stripped.startswith("*countdown:"):
            markers.append(last)
            last = None
    return markers


def test_countdown_markers_helper_on_a_hand_made_program():
    made = ('>> resumeAt = "a"\n*question: one\n\t*countdown: x\n\tNext\n'
            '*question: two\n\t*countdown: y\n\tNext\n'
            '*if: not (resumeAt = "b")\n\t>> resumeAt = "b"\n>> left = 1\n*question: three\n\t*countdown: left\n')
    assert countdown_markers(made) == ["a", None, "b"]


def test_a_reloaded_countdown_is_caught_at_the_top():
    """Path walk 2026-12-24: with a *navigation menu in the program, a countdown that was running
    when the page was reloaded restarts the program from the top when it ends (reproduced in a
    20-line program). Every countdown names itself, and a block before the first page sends the
    flow where the countdown should have gone."""
    assert countdown_markers(GT_MAIN) == ["inhale", "stretch", "jacks", "breathing", "round"]
    guard = section(GT_MAIN, "-- A RELOADED COUNTDOWN", "*label: newTask")
    assert GT_MAIN.index("-- A RELOADED COUNTDOWN") > GT_MAIN.index("\n*program: Unstuck - setup\n"), "after the set-up"
    for marker, label in COUNTDOWN_LANDINGS.items():
        assert f'*if: resumeAt = "{marker}"\n\t*goto: {label}\n' in guard, marker
        assert len(re.findall(r"^\t*\*label: %s$" % label, GT_MAIN, flags=re.M)) == 1, label
    for marker, label in LATER_LANDINGS.items():
        assert f'*if: resumeAt = "{marker}"\n\t*goto: {label}\n' in guard, marker
    assert len(re.findall(r"^\*if: resumeAt = ", guard, flags=re.M)) == len(COUNTDOWN_LANDINGS) + len(LATER_LANDINGS)
    # the page shown after such a jump restarts at the top when it is reloaded or reached with the back
    # arrow, so the block never empties the marker (verified on a private copy: emptied here, a second
    # reload showed the first page; emptied by the answer, the back arrow on the result page did)
    assert '>> resumeAt = ""' not in guard.split("*if: resumeAt =", 1)[1]
    # no deliberate jump may land above the block
    assert GT_MAIN.index("*label: newTask") > GT_MAIN.index("-- A RELOADED COUNTDOWN")
    # answering "Time's up" moves the marker to the page the answer leads to; an entered step to the step page
    times_up = block_under(GT_MAIN, "*question: Time's up. How did it go?")
    moved = {answer: times_up[times_up.index(answer) + 1] for answer in gt_options(GT_MAIN, "*question: Time's up. How did it go?")}
    assert moved == {"I've finished this step": '>> resumeAt = "roundDone"', "I've finished the whole task": '>> resumeAt = "roundDone"',
                     "I got stuck": '>> resumeAt = "step"', "I didn't get started": '>> resumeAt = "step"',
                     "Pick a different step": '>> resumeAt = "step"'}
    assert '>> resumeAt = "step"' in section(GT_MAIN, "*save: action\n", "*goto: confirmStep")
    # emptied by a new task, by Reset and where the exercises begin (so an exercise never meets its own old marker)
    assert '>> resumeAt = ""' in section(GT_MAIN, "*save: taskName", "*label: pickCause")
    assert '>> resumeAt = ""' in gt_children(GT_MAIN, "Yes, reset everything")
    assert '>> resumeAt = ""' in section(GT_MAIN, '*if: cause = "fatigue"', "*question: Which quick resets")
    assert '>> resumeAt = ""' in section(GT_MAIN, "*question: {fearReflection}", "*question: Take one deep inhale")
    # every value the program ever gives the marker is one the block knows
    values = set(re.findall(r'>> resumeAt = "(\w*)"', GT_MAIN))
    assert values == set(COUNTDOWN_LANDINGS) | set(LATER_LANDINGS) | {""}


def test_exercise_countdowns_keep_their_clock_on_a_reload():
    """Path walk 2026-12-24: a reloaded stretch started its 60 seconds again. The end time is set once
    per exercise (the marker doubles as the "already started" flag) and only what is left is counted."""
    for marker, length in (("inhale", "inhaleLength"), ("stretch", "stretchLength"), ("jacks", "jacksLength"),
                           ("breathing", "breathLength")):
        started = block_under(GT_MAIN, f'*if: not (resumeAt = "{marker}")')
        assert started == [f'>> resumeAt = "{marker}"', f">> exerciseEnds = calendar::now + {length}"], marker
    assert GT_MAIN.count(">> exerciseLeft = exerciseEnds - calendar::now") == 4
    assert GT_MAIN.count("*countdown: exerciseLeft") == 4 and GT_MAIN.count("*countdown: timerLeft") == 1
    assert len(re.findall(r"^\t+\*countdown:", GT_MAIN, flags=re.M)) == 5


def test_the_anxiety_start_answers_jump_to_the_timer():
    """Path walk 2026-12-24: left to fall through, the timer page of an anxiety round restarted at the
    *if after the question: a reload started a full new countdown and "Time's up" got a back arrow."""
    assert gt_children(GT_MAIN, "Yes, start the 10-minute timer") == ["*goto: startTimer"]
    assert gt_children(GT_MAIN, "Start the 10-minute timer") == ["*goto: startTimer"]
    assert GT_MAIN.count("*label: startTimer\n>> owlMessages.shuffle") == 1


def test_a_finished_task_is_not_named_in_tomorrows_calendar_event():
    plan = section(GT_MAIN, "*question: What time tomorrow?", "<div class=\"ut-plan\">")
    assert '*if: taskFinished = 1\n\t\t>> planTaskUrl = ""' in plan
    assert plan.index('>> planTaskUrl = ""') < plan.index(">> urlFixes")


def test_the_last_page_says_egg_until_it_hatches():
    done = section(GT_MAIN, "*label: doneForToday", "*button: Start a new task")
    assert '>> owlWord = "owl"\n*if: owlStage < 2\n\t>> owlWord = "egg"' in done
    assert "Your {owlWord} will be here when you come back." in done
    assert "Your owl will be here" not in GT_MAIN


def test_an_unfinished_task_can_be_continued_from_the_last_page():
    """Path walk 2026-12-24: with no saved next step the last page offered only "Start a new task",
    which starts the task's time and its goal again, so a time goal could not outlive a sitting."""
    done = section(GT_MAIN, "*label: doneForToday", "*button: Start a new task")
    assert '>> canContinue = 0\n*if: taskFinished = 0 and nextNote = ""\n\t*if: not (taskName = "")\n\t\t>> canContinue = 1' in done
    offer = block_under(done, "*if: canContinue = 1")
    assert offer == ["*question: When you're back:", "*tip: Task: {taskName}", "Continue this task", "*goto: askAction",
                     "Start a new task", "*goto: newTask"]
    # a saved step keeps its own question, so the two are never shown together
    assert done.index('*if: not (nextNote = "")\n\t*question: When you\'re back:') < done.index("*if: canContinue = 1")


def test_plan_boxes_follow_the_paragraph_gap():
    assert GT_MAIN.count(".program_container .ut-plan p { margin: 0 0 16px !important; }") == 2
    assert ".ut-plan p { margin: 0 0 10px" not in GT_MAIN


def test_getting_unstuck_is_one_list():
    stuck = section(GT_MAIN, "*label: gotStuck", "*question: Where are you stuck?")
    assert stuck.count("<ul>") == 1 and stuck.count("<li>") == 3 and "<li>{askLine}</li>" in stuck


def test_a_reload_keeps_the_timer_clock():
    """Persona test 2026-11-30: a reload restarted the 10 minutes. The end time is stored before
    the page's restart point; only what is left is counted down (verified live: a computed
    duration works and a negative one moves on at once)."""
    timer = section(GT_MAIN, ">> owlMessages.shuffle", "*question: Go do it.")
    assert timer.index(">> timerEnds = calendar::now + timerLength") < timer.index('class="ut-anchor"') \
        < timer.index(">> timerLeft = timerEnds - calendar::now")
    assert "*countdown: timerLeft" in gt_children(GT_MAIN, "*question: Go do it.")


# ---------- Spencer's review (2026-09-04) and Travis's (2026-10-23) ----------
def test_spencer_and_travis_wording():
    for old in ("Lack of motivation:", "Mental fatigue:", "Distractions:", "one-minute", "near water",
                "Fear of the unknown", "thoughts we haven't questioned yet"):
        assert old not in GT_MAIN, old
    assert "stay seated" in GT_MAIN
    assert "Fear of bad news" in gt_options(GT_MAIN, "*question: Briefly describe what you're feeling")
    assert "some outcomes really can go badly." in GT_MAIN
    assert "Try again, or just describe it yourself." in GT_MAIN


def test_motivation_technique_does_not_ask_for_the_tiny_step():
    gt_block = section(GT_MAIN, '*if: cause = "motivation"', '*if: cause = "fatigue"')
    assert "tiny step" not in gt_block
    assert GT_MAIN.count("What's one tiny step you could take right now") == 1


def test_tiredness_offers_three_timed_resets_to_pick_from():
    """Spencer 18 + Igor 2026-11-30: any of stretch, jumping jacks, energetic breathing, or none."""
    choices = gt_options(GT_MAIN, "*question: Which quick resets will you do?")
    assert choices == ["Quick stretch (60 seconds)", "Jumping jacks or marching in place (30 seconds)", "Energetic breathing, seated (30 seconds)"]
    gt_block = section(GT_MAIN, '*if: cause = "fatigue"', '*if: cause = "distraction"')
    assert gt_block.count("*countdown:") == 3
    for choice in choices:  # each choice is counted under its exact text
        assert 'fatigueActivities.count("%s")' % choice in gt_block
    assert len(gt_options(GT_MAIN, "*question: A few quick boosts.")) == 3
    assert len(gt_options(GT_MAIN, "*question: What will you do before you start?")) == 5
    # the cautions are on the choice screen, before anyone picks the breathing
    tip = gt_children(GT_MAIN, "*question: Which quick resets will you do?")[0]
    assert "pregnant" in tip and "epilepsy" in tip
    # "feeling better?" only after something was done, and "Not really" can stop for the day
    assert "*if: fatigueDone > 0" in gt_block
    assert "*goto: doneForToday" in section(GT_MAIN, "\t\t\tNot really\n", "*label: askAction")


def test_a_reload_never_runs_a_reset_that_was_not_ticked():
    """Persona test 2026-11-30: reloading a reset page ran all three. The flags are computed once,
    behind a guard set before the checkbox question."""
    gt_block = section(GT_MAIN, '*if: cause = "fatigue"', '*if: cause = "distraction"')
    assert gt_block.index(">> fatigueComputed = 0") < gt_block.index("*question: Which quick resets")
    guarded = block_under(GT_MAIN, "*if: fatigueComputed = 0")
    assert guarded[0] == ">> fatigueComputed = 1" and len([g for g in guarded if g.startswith(">> picked")]) == 3


def test_not_sure_offers_every_technique():
    """Spencer 26: 'Not sure' asks which technique would help most."""
    question = "*question: Which of these do you think would help most now?"
    options = gt_options(GT_MAIN, question)
    assert [o.split(":")[0] for o in options[:-1]] == ["Anxiety", "Low motivation", "Tiredness", "Difficulty focusing", "Don't know where to start"]
    assert options[-1] == "None of these, go straight to a tiny step."
    picker = section(GT_MAIN, question, "-- TECHNIQUE: DON'T KNOW WHERE TO START")
    assert re.findall(r'>> cause = "(\w+)"', picker) == ["fear", "motivation", "fatigue", "distraction", "uncertain", "unsure"]
    # the picker tests the card picked, which its own answers never change, so the back arrow
    # brings it back
    assert '*if: causeCard = "unsure"' in GT_MAIN and "causeCard =" not in picker


# ---------- Spencer's procrastination workshop (2026-11-24), applied 2026-11-30 ----------
COACH_LINK = "https://www.clearerthinking.org/coaching?utm_source=unstuck&amp;utm_medium=tool&amp;utm_campaign=unstuck_stuck"
WORKSHOP_LINES = [
    "A vague task gets clearer once the first step is concrete. Picture the very first physical action, like opening the file or writing one sentence.",
    "Just start: promise yourself only the first few minutes. Once you've started, you'll often keep going.",
    "Temptation bundling: pair the task with something you enjoy, like a favorite drink or playlist.",
    'If the thought comes back, try saying to yourself: "I\'m having the thought that..." It\'s a thought, not an order, and you can start anyway.',
    "Ten minutes is enough for one tiny step.",
    "Explain it: describe what has you stuck below, as if to someone who knows nothing about the task. Many people find that explaining it is enough to get unstuck.",
    "Getting stuck on the same task more than once is common. If it keeps happening, a coach can help you work out why. Clearer Thinking offers paid coaching:",
    "Before you go: what's the very next step on this task?",
]


@pytest.mark.parametrize("line", WORKSHOP_LINES)
def test_workshop_lines(line):
    assert line in GT_MAIN, line


def test_coaching_note_only_from_the_second_stuck_and_tagged():
    assert GT_MAIN.count(COACH_LINK) == 1
    stuck = section(GT_MAIN, "*label: gotStuck", "*goto: askAction")
    assert stuck.index("*if: stuckCount > 1") < stuck.index(COACH_LINK)


def test_stuck_and_stopping_are_wired():
    timer_options = gt_options(GT_MAIN, "*question: Time's up. How did it go?")
    assert timer_options == ["I've finished this step", "I've finished the whole task", "I got stuck",
                             "I didn't get started", "Pick a different step"]
    stuck_branch = section(GT_MAIN, "\tI got stuck", "\tI didn't get started")
    assert ">> roundPending = 0" in stuck_branch and "*goto: gotStuck" in stuck_branch
    not_started = gt_children(GT_MAIN, "I didn't get started")
    assert ">> roundPending = 0" in not_started and not_started[-1] == "*goto: askAction"
    assert GT_MAIN.count("*goto: stopping") == 2  # the two menus of an unfinished task
    # the next step is optional; an empty one, and every other way out, ends on the goodbye page
    assert "*blank" in gt_children(GT_MAIN, "*question: Before you go")
    for way_out in ("*question: Saved. Next time", "*question: What would you like to do?"):
        assert "That's all for today" in gt_options(GT_MAIN, way_out), way_out
    assert GT_MAIN.count("*goto: doneForToday") == 6
    assert "*default: nextNote" in gt_children(GT_MAIN, "*question: Before you go")
    assert ">> actionDefault = nextNote" in gt_children(GT_MAIN, "Use that step now")


# ---------- plan the next round (implementation intention, 2026-11-30) ----------
def test_plan_next_round_is_asked_once_a_day_after_a_finished_round():
    assert ">> planDate = \"\"" in block_under(GT_MAIN, "*if: not planDate")
    plan = section(GT_MAIN, "-- PLAN THE NEXT ROUND", "*question: What now?")
    assert plan.index("*question: When will you use Unstuck next?") > 0
    assert "*if: not (planDate = planToday)" in plan
    question = block_under(GT_MAIN, "*if: not (planDate = planToday)")
    assert question[0] == "*question: When will you use Unstuck next?"
    assert ">> planDate = planToday" in question, "answered once per day, whichever option"
    assert gt_options(GT_MAIN, "*question: When will you use Unstuck next?") == [
        "Tomorrow, at a time I pick", "Next time I notice I'm avoiding something", "Right now"]
    right_now = block_under(GT_MAIN, "Right now")
    assert right_now[0] == ">> planDate = planToday" and right_now[-1] == "*goto: askAction"
    assert "*goto: newTask" in right_now, "a finished task goes to a new one"
    # it sits between the round's praise and "What now?", and only once in the program
    assert GT_MAIN.index("{roundMessage}") < GT_MAIN.index("-- PLAN THE NEXT ROUND") < GT_MAIN.index("*question: What now?")
    assert GT_MAIN.count("*question: When will you use Unstuck next?") == 1


def test_plan_time_builds_calendar_links_from_the_printed_datetime():
    """GuidedTrack prints datetimes as 'December 1st, 2026, 3:24 PM' (verified live); the team
    repo endpoint parses that and returns a Google Calendar redirect or an .ics."""
    kids = gt_children(GT_MAIN, "*question: What time tomorrow?")
    for k in ("*type: calendar", "*time: yes", "*save: planTime"):
        assert k in kids, k
    time_block = "\n".join(block_under(GT_MAIN, '*if: planKind = "time"'))
    assert ">> planWhen = calendar::date + 1.days + planTime" in time_block
    assert '>> planWhenText = "{planWhen}"' in time_block
    assert '>> planWhenUrl = planWhenText.encode("URL")' in time_block
    assert '>> planTaskUrl = taskName.encode("URL")' in time_block
    # .encode("URL") leaves & # + alone (verified live), which cut the event title at the "&"
    assert '>> urlFixes = [["&", "%26"], ["#", "%23"], ["+", "%2B"]]' in time_block
    assert time_block.index(">> urlFixes") < time_block.index("*for: urlFix in urlFixes") < time_block.index("href=")
    links = re.findall(r'href="([^"]+)"', time_block)
    assert len(links) == 2
    for link, kind in zip(links, ("google", "ics")):
        assert link.startswith(CALENDAR_API + "?to=" + kind)
        assert "when={planWhenUrl}" in link and "task={planTaskUrl}" in link
    assert 'target="_blank"' in time_block.split("to=ics")[0], "Google opens in a new tab, the run stays"
    assert "{planWhenText}. The event is ten minutes long" in time_block


def test_plan_cue_gives_the_if_then_line_and_a_countable_bookmark():
    cue = "\n".join(block_under(GT_MAIN, '*if: planKind = "cue"'))
    assert "If I notice I'm avoiding something, then I open Unstuck and do one round." in cue
    assert 'href="https://programs.clearerthinking.org/unstuck/?src=bookmark" target="_blank"' in cue
    assert "{" not in re.sub(r"<style.*?</style>", "", cue, flags=re.S), "no typed text in this html"


# ---------- the proxy's own tests ----------
@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_suggest_api_node_tests_pass():
    result = subprocess.run([NODE, "--test"], cwd=ROOT / "unstuck" / "unstuck-suggest-api",
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]


def test_first_screen_has_no_privacy_box():
    """Removed by Igor 2026-11-30: testers are told in the invite instead."""
    assert "ut-privacy" not in GT_MAIN


def test_ai_daily_cap_is_100_per_person_and_3_in_fast_mode():
    assert re.findall(r"^\t*>> aiDailyLimit = (\d+)$", GT_MAIN, flags=re.M) == ["100", "3"]


def test_timer_hides_its_answer_and_the_options_follow_with_the_chime():
    timer_page = section(GT_MAIN, ">> roundPending = 1", "*question: Go do it.")
    assert "ul.answers { display: none !important; }" in timer_page
    assert gt_options(GT_MAIN, "*question: Go do it. A few options will appear here once the timer is over.") == ["Continue"]
    options_page = section(GT_MAIN, "*question: Go do it.", "*question: Time's up. How did it go?")
    assert "*audio: https://programs.clearerthinking.org/unstuck/chime.mp3" in options_page
    assert GT_MAIN.count("*audio:") == 1


def test_suggest_with_ai_is_reordered_under_the_text_box_on_the_step_page_only():
    step_page = section(GT_MAIN, "*label: askAction", "*program: Unstuck - owl")
    assert ".component.clickable { order: 2;" in step_page and ".answer_submit { order: 3;" in step_page
    assert GT_MAIN.count("form.answer_textbox { display: contents; }") == 1


def test_task_page_button_reads_start_and_owl_hides_the_stage_name():
    task_page = section(GT_MAIN, "*label: newTask", "*question: What are you procrastinating on?")
    assert '.answer_submit.textbox::after { content: "Start";' in task_page
    assert ".uo-label { display: none; }" in GT_OWL


# ---------- persona test fixes (2026-11-30) ----------
def test_a_finished_task_is_not_offered_more_time():
    menus = [m.start() for m in re.finditer(r"^\*if: taskFinished = 1 and owlStage", GT_MAIN, flags=re.M)]
    assert len(menus) == 2
    for start in menus:
        menu = GT_MAIN[start:GT_MAIN.index("\n*if:", start + 1)]
        options = [l for l in menu.split("\n") if l.startswith("\t\t") and not l.startswith("\t\t\t")]
        assert "\t\tAnother 10 minutes on this task" not in options and "\t\tI'm stopping for now" not in options
        assert "\t\tThat's all for today" in options


def test_an_owl_is_counted_once_and_a_full_owl_hatches_on_the_next_round():
    hatch = section(GT_MAIN, "*label: hatchOwl", "*goto: roundDone")
    assert "*if: owlStage = 6" in hatch and hatch.index("*if: owlStage = 6") < hatch.index("owlsGrownToday + 1")
    credit = section(GT_MAIN, "*if: roundPending = 1", "*label: roundDone")
    assert credit.index("*if: owlStage = 6") < credit.index(">> owlStage = owlStage + 1")
    assert gt_collection(GT_OWL, "owlCaptions")[0].startswith("Finish two rounds")


def test_the_anxiety_path_does_not_grade_answers_or_contradict_a_fact():
    assert "Exactly." not in GT_MAIN
    assert "just a thought, not a fact" not in GT_MAIN
    assert "Sad or heavy-hearted" in gt_options(GT_MAIN, "*question: Briefly describe what you're feeling")
    assert "*if: cause = \"fear\" and roundOfTask = 0" in GT_MAIN


def test_motivation_uses_ten_buttons_and_answers_a_low_score():
    options = gt_options(GT_MAIN, "*question: From 1 to 10, how good would that feel?")
    assert options == [str(n) for n in range(1, 11)]
    assert "*type: slider" not in GT_MAIN
    assert "*if: motivationRating < 5" in GT_MAIN


def test_the_stuck_note_comes_back_and_is_used_once():
    step = section(GT_MAIN, "*label: askAction", "*question: {actionQuestion}")
    assert "You said you're stuck on: {stuckNote}" in step
    assert '>> stuckNote = ""' in section(GT_MAIN, "*save: action\n", "*goto: confirmStep")


def test_reset_asks_first_keeps_the_ai_count_and_never_sits_next_to_a_countdown():
    """Igor 2026-11-30: a Reset button that resets everything after a confirmation. Igor 2026-12-24: ask
    whether they are sure before anything is reset."""
    nav = block_under(GT_MAIN, "*navigation")
    assert nav[0] == "*name: unstuckNav"
    at = nav.index("Reset")
    assert nav[at + 1:at + 5] == ["*html", ANCHOR, f"<style>{NAV_HIDE}</style>", "*question: Reset everything?"], \
        "the question comes before any assignment"
    assert gt_options(GT_MAIN, "*question: Reset everything?") == ["Yes, reset everything", "No, keep everything"]
    assert gt_children(GT_MAIN, "No, keep everything") == [], "No changes nothing"
    assert nav[at + 5].startswith("*tip:") and "can't undo" in nav[at + 5] and "time goal" in nav[at + 5]
    yes = gt_children(GT_MAIN, "Yes, reset everything")
    for var in ("taskName", "stepsDone", "roundOfTask", "goalMinutes", "nextNote", "planDate", "owlStage", "owlsGrownToday", "roundPending"):
        assert any(l.startswith(f">> {var} = ") for l in yes), var
    assert yes[-1] == "*goto: newTask"
    assert not any("aiCalls" in l for l in yes), "a reset must not get round the daily AI limit"
    # leaving a running countdown makes it jump the person forward later: no bar on those pages
    flow = GT_MAIN[GT_MAIN.index("*if: not fast"):]
    assert flow.count(NAV_HIDE) == sum(1 for _, c in gt_lines(GT_MAIN) if c.startswith("*countdown:")) == 5
    for q in [c for c in QUESTIONS_BEFORE_A_COUNTDOWN if any(k.startswith("*countdown") for k in gt_children(GT_MAIN, c))]:
        before = GT_MAIN[:GT_MAIN.index(q)]
        assert before.rfind(NAV_HIDE) > before.rfind("*question:"), q


# ---------------------------------------------------------------- the host page (team repo copy of unstuck/assets/host)
API_DIR = ROOT / "unstuck" / "unstuck-suggest-api"
HOST = ROOT / "unstuck" / "assets" / "host"
COMMUNITY_JS = (HOST / "community.js").read_text()
TEMPLATE = (HOST / "template.liquid").read_text()
STYLE = (HOST / "style.css").read_text()
NAV_LABELS = {"ut-btn-track": "Track your progress", "ut-btn-remind": "Reminders", "ut-btn-reset": "Reset"}
COACHING_URL = "https://www.clearerthinking.org/coaching"


def menu_entries():
    """The entries of the card's More menu, in order: (tag, id, visible label, the opening tag's text)."""
    menu = TEMPLATE[TEMPLATE.index('<div class="ut-menu" id="ut-menu" hidden>'):TEMPLATE.index('<p class="ut-menu-note"')]
    found = re.findall(r'<(button|a) ([^>]*?class="ut-item[^>]*)>.*?<span>([^<]+)</span></(?:button|a)>', menu)
    return [(tag, re.search(r'id="([\w-]+)"', attrs).group(1), label, attrs) for tag, attrs, label in found]


def menu_exits():
    """MENU_EXITS of the page script: the answers it clicks to leave a menu item's screen."""
    return re.findall(r'"([^"]+)"', re.search(r"var MENU_EXITS = \[([^\]]+)\];", COMMUNITY_JS).group(1))


def test_host_page_title_no_logo_and_the_bar_stays_off_screen():
    """Igor 2026-11-30/12-01: the tab title; no logo header and no bug-report line. The program's own
    *navigation bar is kept off-screen (not display:none: the program hides it that way on the screens of
    a menu item, and the page's More menu reads that)."""
    assert "<title>Unstuck | Overcome Procrastination</title>" in TEMPLATE
    assert '<meta property="og:title" content="Unstuck | Overcome Procrastination" />' in TEMPLATE
    assert "ut-top" not in TEMPLATE and "ct-logo.svg" not in TEMPLATE
    assert "Found bugs" not in TEMPLATE
    assert '<script src="/unstuck/community.js" defer></script>' in TEMPLATE
    assert "#program_navigation .navigation_items li" in COMMUNITY_JS and 'getComputedStyle(box).display !== "none"' in COMMUNITY_JS
    assert "left: -9999px !important" in STYLE and "ut-top" not in STYLE


def test_more_menu_entries_open_navigation_items_that_exist():
    """The More menu's three program entries click GuidedTrack navigation items by their exact label."""
    nav = block_under(GT_MAIN, "*navigation")
    for button, label in NAV_LABELS.items():
        assert f'"{button}": "{label}"' in COMMUNITY_JS, label
        assert label in nav, label
    assert "openNav(NAV_ENTRIES[id])" in COMMUNITY_JS
    assert 'on("ut-btn-share", openShare)' in COMMUNITY_JS


def test_one_more_button_lists_every_option_on_every_screen():
    """Igor 2026-12-26: instead of a row of icons, one button, "More", that opens a list of all the options;
    they are there all the time (the icons used to hide during timers and on the screens they opened).
    Reset everything comes last (Igor 2026-12-24: it asks first, and that question is the program's own)."""
    assert "ut-tool\"" not in TEMPLATE and ".ut-tool " not in STYLE and "title=" not in TEMPLATE[TEMPLATE.index('id="ut-tools"'):TEMPLATE.index('id="ut-share"')]
    more = re.search(r'<button type="button" class="ut-more" id="ut-btn-more" aria-expanded="false" aria-controls="ut-menu">([^<]+)<svg', TEMPLATE)
    assert more and more.group(1) == "More"
    entries = menu_entries()
    assert [(i, label) for _, i, label, _ in entries] == [
        ("ut-btn-track", "Track your progress"), ("ut-btn-remind", "Reminder emails"), ("ut-btn-share", "Share Unstuck"),
        ("ut-btn-coaching", "Get Coaching"), ("ut-btn-reset", "Reset everything")]
    # only the reminders entry can be missing (while reminder emails are switched off on the server)
    assert [i for _, i, _, attrs in entries if re.search(r"\bhidden\b", attrs)] == ["ut-btn-remind"]
    assert 'show($("ut-btn-remind"), remindersOn);' in COMMUNITY_JS
    sync = COMMUNITY_JS[COMMUNITY_JS.index("function syncMenu()"):COMMUNITY_JS.index("function openMenu()")]
    assert 'show($("ut-tools"), true);' in sync
    assert "navUsable" not in COMMUNITY_JS, "no entry is hidden because of the page that is showing"
    assert sync.count("show(") == 3, "the reminders entry, the menu's box, and the note for a typed screen"
    # the menu closes with a click elsewhere, with Escape, with a second click on More, and when the page moves on
    assert 'if (!$("ut-tools").contains(e.target)) closeMenu();' in COMMUNITY_JS
    assert 'if (!$("ut-menu").hidden) { closeMenu(); $("ut-btn-more").focus(); }' in COMMUNITY_JS
    assert 'on("ut-btn-more", function () { if ($("ut-menu").hidden) openMenu(); else closeMenu(); });' in COMMUNITY_JS
    footer = TEMPLATE[TEMPLATE.index("<footer"):TEMPLATE.index("</footer>")]
    assert "Reset" not in footer and "<button" not in footer
    assert 'id="ut-reset"' not in TEMPLATE and "#ut-reset" not in STYLE and '"ut-reset"' not in COMMUNITY_JS
    assert "confirm(" not in COMMUNITY_JS, "one confirmation, the program's: a second dialog would ask twice"


def test_get_coaching_opens_the_coaching_page_in_a_new_tab():
    """Igor 2026-12-26: a "Get Coaching" entry that sends people to clearerthinking.org/coaching. A new tab,
    like the site's other Get Coaching buttons, so the task and any running timer stay where they are. The
    utm tags are those buttons' convention with a campaign of its own, and the whole address stays under
    100 characters, where GA4 cuts a clicked link's address."""
    tag, _, label, attrs = next(e for e in menu_entries() if e[1] == "ut-btn-coaching")
    assert tag == "a" and label == "Get Coaching"
    href = re.search(r'href="([^"]+)"', attrs).group(1).replace("&amp;", "&")
    assert href == COACHING_URL + "?utm_source=tools&utm_medium=banner&utm_campaign=unstuck"
    assert len(href) < 100
    assert 'target="_blank"' in attrs and 'rel="noopener"' in attrs
    assert 'on("ut-btn-coaching", closeMenu);' in COMMUNITY_JS
    assert "location.href" not in COMMUNITY_JS and "window.open" not in COMMUNITY_JS, "the link does the work, not the script"


def nav_items():
    """{item name: (indent, content) lines of its body} for the three items of the *navigation block."""
    nav = gt_lines(GT_MAIN[GT_MAIN.index("*navigation"):GT_MAIN.index("*if: not fast")])
    items, name = {}, None
    for indent, content in nav[1:]:
        if indent == 1 and not content.startswith("*"):
            name = content
            items[name] = []
        elif name and indent > 1:
            items[name].append((indent, content))
    return items


TYPED_MENU_QUESTIONS = {"*question: How many minutes in total?", "*question: Your email address", "*question: Newsletter (optional)"}


def test_the_more_menu_can_leave_every_screen_of_an_item_but_the_typed_ones():
    """GuidedTrack returns from a menu item to "the page the person was on". An item opened while another
    item's screen is showing therefore returns to that screen for ever (seen on the live page 2026-12-26:
    Reset opened from the tracker and answered "No", after which "Back to Unstuck" led back to the
    tracker every time). The More menu is on every screen, so the page script first leaves the open screen
    by the answer that closes it and changes nothing, and only then opens the item. That needs every
    question of an item to offer such an answer. The typed questions cannot; there the script greys out
    the three program entries and says why."""
    exits = menu_exits()
    assert set(exits) == {"Back to Unstuck", "No, keep everything", "Never mind"} | REMIND_CLOSING
    items = nav_items()
    assert list(items) == ["Track your progress", "Reminders", "Reset"]
    without_exit, seen = set(), set()
    for name, body in items.items():
        for i, (_, content) in enumerate(body):
            if content.startswith("*question:"):
                kids = children_at(body, i)
                offered = [k for k in kids if k in exits]
                seen.update(offered)
                if not offered:
                    without_exit.add(content)
            if content in exits:
                # leaving changes nothing: the answer runs no line of its own, or only the jump to the item's end
                under = children_at(body, i)
                assert under == [] or (len(under) == 1 and under[0].startswith("*goto: ")), (name, content, under)
        assert not any(c.startswith("*countdown") for _, c in body), "a countdown would make a menu screen look like the main flow"
    assert without_exit == TYPED_MENU_QUESTIONS
    assert seen == set(exits), "no answer in the list that the program does not offer"
    # how the script tells a menu screen from the rest, and what it does on one
    menu_screen = COMMUNITY_JS[COMMUNITY_JS.index("function inMenuScreen()"):COMMUNITY_JS.index("function menuExit()")]
    assert 'getComputedStyle(box).display !== "none"' in menu_screen and '".program_container .main #countdown"' in menu_screen
    pursue = COMMUNITY_JS[COMMUNITY_JS.index("function pursue()"):COMMUNITY_JS.index("// ---------------------------------------------------------------- the \"More\" menu")]
    assert pursue.index("if (inMenuScreen()) {") < pursue.index("exit.click();") < pursue.index("li.click();"), "leave first, open after"
    assert 'if (key === leftPage || key === "") return;' in pursue, "one click per screen: it waits for the screen to change"
    assert "Date.now() - wantedAt > WANTED_FOR_MS" in pursue, "a choice that could not be carried out is dropped, never opened later"
    assert "if (inMenuScreen() && openItem === label) return;" in COMMUNITY_JS, "the item already showing is left alone"
    sync = COMMUNITY_JS[COMMUNITY_JS.index("function syncMenu()"):COMMUNITY_JS.index("function openMenu()")]
    assert "Object.keys(NAV_ENTRIES).forEach(function (id) { $(id).disabled = held; });" in sync
    assert 'show($("ut-menu-note"), held);' in sync
    assert '<p class="ut-menu-note" id="ut-menu-note" hidden>Finish this screen to use the greyed-out options.</p>' in TEMPLATE
    assert ".ut-item:disabled {" in STYLE


# ---------------------------------------------------------------- page fixes from the path walk (2026-12-24)
def css_rule(selector):
    """The declarations of the rule in style.css whose selector (the text before its "{") ends with `selector`."""
    at = STYLE.index(selector + " {")
    return STYLE[at + len(selector) + 2:STYLE.index("}", at)]


def px(rule, prop):
    """The four sides (top, right, bottom, left) in px of a `margin` or `padding` declaration in a rule."""
    nums = [float(n) for n in re.findall(r"(-?[\d.]+)(?:px)?", re.search(prop + r":\s*([^;]+);", rule).group(1))]
    if len(nums) == 1:
        return nums * 4
    if len(nums) == 2:
        return nums * 2
    if len(nums) == 3:
        return [nums[0], nums[1], nums[2], nums[1]]
    return nums


def test_px_reads_css_shorthand_as_worked_out_by_hand():
    assert px("margin: 8px 0 6px;", "margin") == [8, 0, 6, 0]
    assert px("x: 1; padding: 13px 46px 13px 18px !important;", "padding") == [13, 46, 13, 18]
    assert px("margin: 16px 0;", "margin") == [16, 0, 16, 0]
    assert px("margin: 4px;", "margin") == [4, 4, 4, 4]


def test_a_long_unbroken_text_wraps_inside_the_card():
    """A pasted link as the task ran out of the card and made a phone page scroll sideways."""
    assert "overflow-wrap: anywhere;" in css_rule(".ut-card")


def test_a_tip_sits_one_blank_line_under_its_question():
    """The design rule (16px between paragraphs) also holds between a question and its tip: they sat 6px
    apart, which read as two stacked lines where the question is itself a message. The two are blocks one
    under the other, so their margins COLLAPSE into the larger one (measured on the preview of 2026-12-25:
    6px and 10px gave a 10px gap, not 16)."""
    paragraph_gap = px(css_rule(".program_container .main .text p,\n.program_container .main p"), "margin")[0]
    under_prompt = px(css_rule(".program_container .main .question .prompt"), "margin")[2]
    above_tip = px(css_rule(".program_container .main .question .tip"), "margin")[0]
    assert paragraph_gap == 16 and max(under_prompt, above_tip) == paragraph_gap


def test_hover_does_not_look_like_a_chosen_answer():
    """Blue is the look of a picked or focused answer. The answer under the pointer on a fresh page read as
    preselected, and unticked boxes showed GuidedTrack's hover tick: an unticked box has no aria-checked
    attribute at all, so a rule written for aria-checked="false" never matched."""
    hover = css_rule(".program_container .main ul.answers li.answer:hover")
    assert hover.strip() == "border-color: var(--ct-hover-line);"
    colours = dict(re.findall(r"(--ct-[\w-]+):\s*(#[0-9a-f]{6});", STYLE))
    assert colours["--ct-hover-line"] not in (colours["--ct-blue"], colours["--ct-blue-dark"], colours["--ct-line"])
    r, g, b = (int(colours["--ct-hover-line"][i:i + 2], 16) for i in (1, 3, 5))
    assert max(r, g, b) - min(r, g, b) < 30, "a grey, not a colour"
    assert '[aria-checked="false"]' not in STYLE.replace('never aria-checked="false"', "")
    assert STYLE.count('li.answer:hover span[role="checkbox"]:not([aria-checked="true"])') == 3
    # The cause page's own style, in the program, paints a hovered answer blue (seen on the preview of
    # 2026-12-25: the fix above did nothing there). While that rule exists the stylesheet must outrank it:
    # the same selector with more classes in front, so the order of the two style blocks does not matter.
    in_program = ".program_container .main ul.question_multiple_choice li.answer:hover"
    if in_program in GT_MAIN:
        outranks = ".ut-body " + in_program.replace(":hover", ":not(:only-child):not(:focus-visible):hover")
        on_a_phone, with_a_pointer = re.finditer(re.escape(outranks) + r" \{([^}]*)\}", STYLE)
        assert "".join(on_a_phone.group(1).split()) == "border-color:var(--ct-line);background:#fff;"
        assert "".join(with_a_pointer.group(1).split()) == "border-color:var(--ct-hover-line);"
        between = STYLE[on_a_phone.end():with_a_pointer.start()]
        assert between.strip() == "@media (hover: hover) {", "only the second one is for devices that hover"


def test_checkbox_sits_inside_its_row_and_the_label_uses_the_width():
    """GuidedTrack offsets the box with `right` (which pulled it onto the row's left border) and caps the
    label at 85% of the row (which wrapped options early on a phone)."""
    box = css_rule('.ut-body .program_container .main ul.question_checkbox li.answer span[role="checkbox"]')
    for side in ("top", "left", "right", "bottom"):
        assert f"{side}: auto !important;" in box, side
    label = css_rule(".ut-body .program_container .main ul.question_checkbox li.answer label")
    assert "max-width: none !important;" in label and "min-width: 0;" in label


def test_the_other_field_looks_like_the_other_text_fields():
    """ "Other (please specify)" had side borders only, square corners and a tick over the typed text."""
    field = css_rule(".ut-body .program_container .main ul.answers li.edit-answer .form-control")
    assert "border: 1.5px solid var(--ct-line) !important;" in field and "border-radius: 14px !important;" in field
    top, right, bottom, left = px(field, "padding")
    assert right >= 44 > left, "room on the right for GuidedTrack's tick"
    assert "border: 0 !important;" in css_rule(".ut-body .program_container .main ul.answers li.edit-answer")


def test_share_box_shows_its_link_copies_it_alone_and_closes_with_the_page():
    """The sentence ends in a colon, so the link is shown under it; "Copy link" copies the link alone; and
    the box closes when the program moves to another page, also by itself at the end of a timer."""
    box = TEMPLATE[TEMPLATE.index('id="ut-share"'):TEMPLATE.index("{% include 'guidedtrack.liquid' %}")]
    assert box.index('id="ut-share-text"') < box.index('id="ut-share-url"') < box.index('id="ut-share-copy"')
    assert '$("ut-share-url").textContent = PAGE.replace(' in COMMUNITY_JS
    copy = COMMUNITY_JS[COMMUNITY_JS.index("function copyShare()"):COMMUNITY_JS.index("// ---------------------------------------------------------------- completion code")]
    assert 'copyText(shareUrl("copy"), ' in copy and "shareText()" not in copy
    helper = COMMUNITY_JS[COMMUNITY_JS.index("function copyText(value, done)"):COMMUNITY_JS.index("function copyShare()")]
    assert "navigator.clipboard.writeText(value).then(done, " in helper
    for sentence in re.findall(r'return "([^"]+)";', COMMUNITY_JS[COMMUNITY_JS.index("function shareText()"):COMMUNITY_JS.index("function shareUrl(")]):
        assert sentence.endswith("Free to try:"), sentence
    key = COMMUNITY_JS[COMMUNITY_JS.index("function pageKey()"):COMMUNITY_JS.index("var lastPage")]
    assert '".program_container .main h3, .program_container .main .prompt"' in key
    assert "countdown" not in key and "clock" not in key, "a countdown rewrites its clock every second"
    assert "readPass(); closeBoxesOnNewPage(); syncMenu(); pursue();" in COMMUNITY_JS
    closing = COMMUNITY_JS[COMMUNITY_JS.index("function closeBoxesOnNewPage()"):COMMUNITY_JS.index("var queued")]
    assert 'show($("ut-share"), false);' in closing and "closeMenu();" in closing
    assert ".ut-share-url {" in STYLE


def test_the_scoreboard_is_gone():
    """Igor 2026-12-24: get rid of the scoreboard. Nothing of it is shown or run on the page, and the
    program no longer mentions it to anyone."""
    for name, text in (("template", TEMPLATE), ("script", COMMUNITY_JS), ("style", STYLE)):
        for part in ("ut-board", "ut-btn-board", "ut-tab-", "ut-stage", "toggleBoard", "nickname", "setInterval"):
            assert part not in text, f"{part} in the {name}"
        assert not re.search(r"ut-me(?!nu)", text), f"ut-me (the scoreboard's own row; ut-menu is the More menu) in the {name}"
    assert "Scoreboard" not in TEMPLATE
    assert "method: \"POST\"" not in COMMUNITY_JS, "the page sends nothing to the server anymore"
    for name, text in GT_FILES.items():
        shown = [content for _, content in gt_lines(text)]
        assert not any("scoreboard" in line.lower() for line in shown), name
    for gone in ("boardRoundsToday", "boardRoundsDate", "boardTodayMinutes", "boardNick"):
        assert gone not in GT_MAIN + GT_OWL + GT_SETUP, gone


def test_page_script_never_writes_html_from_data():
    assert "innerHTML" not in COMMUNITY_JS and "insertAdjacentHTML" not in COMMUNITY_JS
    assert "https://unstuck-suggest-api.vercel.app" in COMMUNITY_JS


def test_every_server_field_guidedtrack_reads_is_always_sent():
    """A missing key is a runtime error in GuidedTrack, so each it["x"] read after a call to the board or
    reminder endpoint must be among the fields that endpoint always returns."""
    board = (API_DIR / "api" / "board.js").read_text()
    remind = (API_DIR / "api" / "remind.js").read_text()
    board_fields = set(re.findall(r"(\w+):", board[board.index("forGuidedTrack({ ok: false"):].split("\n")[0]))
    remind_fields = set(re.findall(r"(\w+):", remind[remind.index("const base = {"):].split("\n")[0]))
    blocks = GT_MAIN.split("*service: unstuckSuggest")[1:]
    checked = 0
    for block in blocks:
        path = re.search(r"\*path: (\S+)", block).group(1)
        body = block.split("*error")[0]
        reads = set(re.findall(r'it\["(\w+)"\]', body))
        if path == "/api/board":
            assert reads <= board_fields, reads - board_fields
            checked += 1
        elif path == "/api/remind":
            assert reads <= remind_fields, reads - remind_fields
            checked += 1
    assert checked == 4


def test_a_round_is_reported_once_and_only_for_reminder_subscribers():
    """Until 2026-12-24 every round went to the server, for the scoreboard. With that gone, a round leaves
    GuidedTrack only for people who asked for reminder emails."""
    credit = block_under(GT_MAIN, "*if: roundPending = 1")
    assert '>> boardRoundId = "{boardId}-{roundsLifetime}"' in credit and ">> boardPost = 1" in credit
    assert credit.index(">> roundsLifetime = roundsLifetime + 1") < credit.index(">> boardRoundId = \"{boardId}-{roundsLifetime}\"")
    post = block_under(GT_MAIN, "*if: boardPost = 1")
    assert post[0] == ">> boardPost = 0", "the flag is cleared before the call, so a reload cannot send it twice"
    assert post[1] == ">> remindFlag = 0"
    assert post[2] == '*if: remindState = "on" or remindState = "pending"' and post[3] == ">> remindFlag = 1"
    assert post[4] == "*if: remindFlag = 1" and post[5] == "*service: unstuckSuggest", "no reminders, no call"
    assert block_under(GT_MAIN, "*if: remindFlag = 1")[0] == "*service: unstuckSuggest"
    assert GT_MAIN.index("*label: roundDone") < GT_MAIN.index("*if: boardPost = 1")
    hatch = GT_MAIN[GT_MAIN.index("*label: hatchOwl"):]
    assert '>> boardRoundId = ""' in hatch and ">> boardPost = 1" in hatch


def test_no_chat_anywhere_and_the_page_gets_only_the_owl_stage():
    """Igor 2026-12-01 dropped the chat (too distracting) after it was built: nothing of it may remain.
    The hidden #ut-pass element now carries the owl stage alone (for the share wording): the person's
    server id and minutes were for the scoreboard."""
    for text in (GT_MAIN, GT_OWL, COMMUNITY_JS, TEMPLATE):
        assert "chat" not in text.lower()
    assert not (API_DIR / "api" / "chat.js").exists()
    assert '<div id="ut-pass" hidden><span class="ut-pass-owl">{owlStage}</span></div>' in GT_SETUP
    assert "ut-pass-id" not in GT_SETUP + COMMUNITY_JS and "ut-pass-min" not in GT_SETUP + COMMUNITY_JS
    assert 'querySelectorAll("#ut-pass .ut-pass-owl")' in COMMUNITY_JS, "a page can carry several; the last is the newest"
    assert "all[all.length - 1]" in COMMUNITY_JS


def test_reminder_signup_says_it_can_be_stopped_and_only_follows_a_day_of_use():
    """Igor 2026-12-01: say they can stop anytime, and that no email goes out on days they don't use it."""
    tip = [l for l in block_under(GT_MAIN, "*question: Get a reminder email?") if l.startswith("*tip:")][0]
    assert "No email on days you don't use it" in tip and "stop anytime" in tip
    assert "Also send me the Clearer Thinking newsletter" in GT_MAIN


def test_runs_started_before_a_variable_existed_get_it_first():
    """Igor 2026-12-01: his run (started before the scoreboard existed) showed "You're on today's scoreboard
    as ." and could not join: a run in progress never re-runs the top of the program. So every user of the
    reminder and time-goal variables calls "Unstuck - setup" first."""
    for var in ("boardId", "remindState", "remindEmail", "roundsLifetime", "boardPost", "boardRoundId", "goalMinutes"):
        assert f"*if: not {var}" in GT_SETUP, var
        assert f"*if: not {var}" not in GT_MAIN, f"{var} is set in one place only"
    assert "*page" not in GT_SETUP and "*question" not in GT_SETUP
    nav = block_under(GT_MAIN, "*navigation")
    # each item opens on one page first, and setup runs right after that page's marker
    for item, first in (("Track your progress", "trackShow"), ("Reminders", "remindShow")):
        at = nav.index(f"*label: {first}")
        assert nav[nav.index(item) + 1] == f"*goto: {first}", item
        assert nav[at + 1:at + 5] == ["*html", ANCHOR, f"<style>{NAV_HIDE}</style>", "*program: Unstuck - setup"], item
    assert block_under(GT_MAIN, "*if: roundPending = 1")[1] == "*program: Unstuck - setup"
    assert GT_MAIN[GT_MAIN.index("*label: hatchOwl"):].split("\n")[2].strip() == "*program: Unstuck - setup"
    assert GT_OWL.index("*program: Unstuck - setup") < GT_OWL.index("<div class=\"uo-card\">"), "the owl card runs it on most pages"


# ---------------------------------------------------------------- Track your progress (Igor 2026-12-24)
TRACK = "\n".join(block_under(GT_MAIN, "Track your progress"))
GOAL_QUESTION = "*question: How long do you want to work on this task in total?"


def test_time_on_a_task_is_ten_minutes_per_finished_round():
    """One source for the time: roundOfTask, which only the round credit raises (test_a_round_is_credited_once)."""
    sets = [c for _, c in gt_lines(GT_MAIN) if c.startswith(">> taskMinutes =")]
    assert len(sets) == 3 and set(sets) == {">> taskMinutes = roundOfTask * 10"}, sets
    assert "Each finished round adds 10 minutes." in TRACK
    assert "{taskMinutes} minutes</p>" in TRACK and "{taskMinutes} of {goalMinutes} minutes</p>" in TRACK


def test_the_time_goal_is_optional_and_set_only_from_track_your_progress():
    """Igor 2026-12-24 (his choice of three): no new question in the flow; the goal is set, changed and
    removed from the Track your progress screen."""
    nav_end = GT_MAIN.index("*if: not fast")
    for q in (GOAL_QUESTION, "*question: Your time goal", "*question: How many minutes in total?"):
        assert q in TRACK, q
        assert q not in GT_MAIN[nav_end:], f"{q} is never asked in the flow"
    picks = gt_options(GT_MAIN, GOAL_QUESTION)
    assert picks == ["30 minutes", "1 hour", "2 hours", "Another amount", "Never mind"]
    for label, minutes in (("30 minutes", 30), ("1 hour", 60), ("2 hours", 120)):
        assert gt_children(GT_MAIN, label) == [f">> goalMinutes = {minutes}"], label
    assert gt_children(GT_MAIN, "Never mind") == [], "Never mind keeps the goal as it was"
    assert gt_children(GT_MAIN, "Another amount") == ["*goto: trackCustom"]
    assert gt_children(GT_MAIN, "Set a time goal") == gt_children(GT_MAIN, "Change my goal") == ["*goto: trackPick"]
    assert gt_children(GT_MAIN, "Remove my goal") == [">> goalMinutes = 0", "*goto: trackShow"], "then the tracker again"
    after_pick = TRACK[TRACK.index("Never mind"):].split("\n")
    assert after_pick[1] == "*goto: trackShow", "every answer but Another amount shows the tracker again"
    assert "optional" in TRACK.lower()


def test_a_custom_goal_must_be_10_to_6000_minutes():
    custom = section(TRACK, "*label: trackCustom", "*label: trackShow").split("\n")
    assert "*type: number" in custom and "*save: goalTry" in custom
    assert "*if: goalTry >= 10 and goalTry <= 6000" in custom
    assert custom[custom.index("*if: goalValid = 1") + 1] == ">> goalMinutes = goalTry.round"
    assert "*question: That needs to be a number from 10 to 6000." in custom
    assert gt_children(GT_MAIN, "Try another number") == ["*goto: trackCustom"], "it asks again"
    invalid = block_under(GT_MAIN, "*question: That needs to be a number from 10 to 6000.")
    assert invalid == ["Try another number", "*goto: trackCustom", "Never mind"], "Never mind falls through to the tracker"


def test_the_goal_belongs_to_the_task():
    """A new task and a Reset both clear it."""
    after_task = section(GT_MAIN, "*save: taskName", "*label: pickCause")
    assert ">> goalMinutes = 0" in after_task and ">> roundOfTask = 0" in after_task
    assert ">> goalMinutes = 0" in gt_children(GT_MAIN, "Yes, reset everything")


def test_the_track_screen_copes_with_no_task_and_shows_the_finished_steps():
    nothing = block_under(GT_MAIN, "*question: Nothing to track yet")
    assert nothing[0].startswith("*tip: Once you start a task") and nothing[1:] == ["*back: no", "Back to Unstuck", "*goto: trackEnd"]
    assert gt_children(GT_MAIN, "*if: trackHasTask = 0") == ["*goto: trackNothing"]
    lines = block_under(GT_MAIN, "Track your progress")
    assert lines.index("*if: taskName") < lines.index('*if: not (taskName = "")'), "an unset name is never compared"
    assert "*for: doneStep in stepsDone" in lines and "✓ {doneStep}" in lines
    assert "Task: {taskName} (finished)" in lines and "Task: {taskName}" in lines
    # every state of the screen has a way back
    assert TRACK.count("Back to Unstuck") == 3
    # the bar's width is the only inline style, a number the program computed (capped at 100)
    assert 'style="width: {goalPercent}%"' in TRACK and ">> goalPercent = 100" in lines


STARTS_A_PAGE = ("*if", "*while", "*for", "*program", "*service")


def children_at(lines, i):
    """The direct children of line i in a list of (indent, content): the lines one level deeper, up to the
    next line that is not deeper than line i."""
    indent = lines[i][0]
    kids = []
    for ind, content in lines[i + 1:]:
        if ind <= indent:
            break
        if ind == indent + 1:
            kids.append(content)
    return kids


def test_children_at_stops_at_the_next_sibling():
    lines = gt_lines("\t*question: A\n\t\tyes\n\t\t\t>> x = 1\n\t\tno\n\t*question: B\n\t\t*back: no\n\t\tmaybe")
    assert children_at(lines, 0) == ["yes", "no"], "not B's *back: no"
    assert children_at(lines, 4) == ["*back: no", "maybe"]
    assert children_at(lines, 6) == []


def menu_item_problems(nav_lines, item, leave_questions, closing_answers):
    """What would let a menu item freeze or trap the page (see NO LOOP IN A MENU ITEM in Unstuck.gt).
    nav_lines: (indent, content) of the *navigation block; item: the item's name; leave_questions: the
    questions a person leaves the item by; closing_answers: the answers that close it. Returns a list of
    problems, empty when the item is safe."""
    start = next(i for i, (indent, c) in enumerate(nav_lines) if c == item and indent == 1)
    body = []
    for indent, content in nav_lines[start + 1:]:
        if indent <= 1:
            break
        body.append((indent, content))
    problems = []
    end_label = body[-1][1] if body and body[-1][1].startswith("*label: ") else None
    page_hides = False   # has the current page hidden the bar yet?
    page_block = None    # the indent of the *page block we are inside, if any
    for i, (indent, content) in enumerate(body):
        if page_block is not None and indent <= page_block:
            page_block = None
            page_hides = False           # the *page block is over: what follows is the next page
        if content == "*page":
            page_block = indent
            page_hides = False           # a *page starts a page of its own, with its own style block inside
        if NAV_HIDE in content:
            page_hides = True
        if content.startswith("*question:"):
            kids = children_at(body, i)
            if not page_hides:
                problems.append(f"the bar is not hidden on the page of {content!r}")
            if content in leave_questions and "*back: no" not in kids:
                problems.append(f"{content!r} leaves the back arrow on the page the person returns to")
            if ("*type: number" in kids or "*type: text" in kids) and page_block is None:
                page_hides = False       # a typed answer ends the page; an option's *goto lands on a label
        if content.startswith("*label:"):
            page_hides = False           # a label starts a new page here: each one is reached by *goto
        if content in closing_answers:
            # what runs between this answer and the end of the item
            under = []
            for ind, c in body[i + 1:]:
                if ind <= indent:
                    break
                under.append(c)
            if under:
                if not end_label or under != ["*goto: " + end_label[len("*label: "):]]:
                    problems.append(f"{content!r} runs {under} before the item ends")
            else:
                rest = [c for _, c in body[i + 1:]]
                if rest and rest != [end_label]:
                    problems.append(f"{content!r} is followed by {rest[0]!r}: it must be the item's last line or jump to its end")
    return problems


def test_menu_item_checker_on_hand_made_items():
    hide = f"<style>{NAV_HIDE}</style>"
    top = f"\tTrack\n\t\t*html\n\t\t\t{hide}\n"
    ask, back = {"*question: Goal"}, {"Back"}
    good = gt_lines(top + "\t\t*question: Goal\n\t\t\t*back: no\n\t\t\tBack")
    assert menu_item_problems(good, "Track", ask, back) == []
    # the shape that froze: a condition runs after the closing answer (a loop, or a second *if block)
    for after in ("\t\t*if: goal > 0\n\t\t\t*question: Other\n\t\t\t\tx", "\t\t*while: s = 1\n\t\t\tx"):
        frozen = gt_lines(top + "\t\t*question: Goal\n\t\t\t*back: no\n\t\t\tBack\n" + after)
        assert any("is followed by" in p for p in menu_item_problems(frozen, "Track", ask, back)), after
    work_after = gt_lines(top + "\t\t*question: Goal\n\t\t\t*back: no\n\t\t\tBack\n\t\t\t\t>> x = 1")
    assert menu_item_problems(work_after, "Track", ask, back) == ["'Back' runs ['>> x = 1'] before the item ends"]
    # two closing questions: the first jumps to the end label, the second is the last line before it
    two = gt_lines(top + "\t\t*question: Goal\n\t\t\t*back: no\n\t\t\tBack\n\t\t\t\t*goto: trackEnd\n\t\t*label: other\n\t\t*html\n\t\t\t"
                   + hide + "\n\t\t*question: Goal\n\t\t\t*back: no\n\t\t\tBack\n\t\t*label: trackEnd")
    assert menu_item_problems(two, "Track", ask, back) == []
    bare = gt_lines("\tTrack\n\t\t*question: Goal\n\t\t\tBack")
    assert len(menu_item_problems(bare, "Track", ask, back)) == 2, "bar shown, and the arrow left on"
    second_page = gt_lines(top + "\t\t*question: A\n\t\t\tx\n\t\t*label: two\n\t\t*question: Goal\n\t\t\t*back: no\n\t\t\tBack")
    assert menu_item_problems(second_page, "Track", ask, back) == ["the bar is not hidden on the page of '*question: Goal'"]
    # a *page: its questions share one page, whose style block sits INSIDE it; the page after it starts bare
    form = "\t\t*page\n\t\t\t*html\n\t\t\t\t" + hide + "\n\t\t\t*question: Email\n\t\t\t\t*type: text\n\t\t\t*question: News\n\t\t\t\tx\n"
    last = "\t\t*question: Goal\n\t\t\t*back: no\n\t\t\tBack"
    assert menu_item_problems(gt_lines("\tTrack\n" + form + "\t\t*html\n\t\t\t" + hide + "\n" + last), "Track", ask, back) == []
    assert menu_item_problems(gt_lines("\tTrack\n" + form + last), "Track", ask, back) == ["the bar is not hidden on the page of '*question: Goal'"]
    outside = gt_lines(top + "\t\t*page\n\t\t\t*question: Email\n\t\t\t\t*type: text\n\t\t\t*question: News\n\t\t\t\tx")
    assert menu_item_problems(outside, "Track", ask, back) == [
        "the bar is not hidden on the page of '*question: Email'", "the bar is not hidden on the page of '*question: News'"]


def test_a_menu_item_cannot_freeze_or_trap_the_page():
    """Path walk 2026-12-24: the tab froze (100% CPU) on "Back to Unstuck" after a tracker visit and a reload.
    Bisected in small programs: after a reload an item must run nothing that can start a page between its
    closing answer and its end. All three items are built that way (Reminders since 2026-12-25)."""
    nav = gt_lines(GT_MAIN[GT_MAIN.index("*navigation"):GT_MAIN.index("*if: not fast")])
    leave = {"*question: Nothing to track yet", "*question: Your time goal", "*question: Reset everything?"}
    closing = {"Back to Unstuck", "No, keep everything"}
    assert menu_item_problems(nav, "Track your progress", leave, closing) == []
    assert menu_item_problems(nav, "Reset", leave, closing) == []
    track = block_under(GT_MAIN, "Track your progress")
    assert sum(1 for c in track if c in closing) == 3
    assert not any(c.startswith("*while") for c in track) and not re.search(r"\btrackStep\b", GT_MAIN)
    assert track[-1] == "*label: trackEnd" and track[-2] == "Back to Unstuck"
    labels = [c for c in track if c.startswith("*label:")]
    assert labels == ["*label: trackPick", "*label: trackCustom", "*label: trackShow", "*label: trackNothing",
                      "*label: trackGoalSet", "*label: trackEnd"]
    # the page after the typed number starts with the marker too, so *back: no works when it shows the tracker
    after_number = TRACK[TRACK.index("*save: goalTry"):].split("\n")
    assert after_number[1:4] == ["*html", ANCHOR, f"<style>{NAV_HIDE}</style>"]
    # Reset closes on its last line; Yes leaves for the task question
    reset = nav[[c for _, c in nav].index("Reset"):]
    assert reset[-1][1] == "No, keep everything"


REMIND_CLOSING = {"Back to Unstuck", "No thanks", "OK", "Keep them", "Never mind"}
REMIND_TO_THE_FORM = ("Yes, set it up", "Send it again or use another email", "Try again")


def reminders_item():
    """(indent, content) lines of the Reminders item, the item's own line left out."""
    nav = gt_lines(GT_MAIN[GT_MAIN.index("*navigation"):GT_MAIN.index("*if: not fast")])
    start = next(i for i, (indent, c) in enumerate(nav) if c == "Reminders" and indent == 1)
    body = []
    for indent, content in nav[start + 1:]:
        if indent <= 1:
            break
        body.append((indent, content))
    return nav, body


def test_reminders_item_cannot_freeze_or_trap_the_page():
    """Rebuilt 2026-12-25 like the tracker: it closed through a *while loop and ran *if blocks after its
    closing answers, the shape that froze the tab. Every question a person can leave by is checked."""
    nav, body = reminders_item()
    lines = [c for _, c in body]
    leave = {c for i, (_, c) in enumerate(body) if c.startswith("*question:") and REMIND_CLOSING & set(children_at(body, i))}
    assert len(leave) == 8, sorted(leave)
    assert menu_item_problems(nav, "Reminders", leave, REMIND_CLOSING) == []
    # every answer that closes the item jumps straight to its last line
    closers = [i for i, (_, c) in enumerate(body) if c in REMIND_CLOSING]
    assert len(closers) == 8 and all(children_at(body, i) == ["*goto: remindEnd"] for i in closers)
    assert lines[-1] == "*label: remindEnd" and not any(c.startswith(("*while", "*for", "*button")) for c in lines)
    assert not re.search(r"\bremindStep\b", GT_MAIN), "the old loop's state"
    assert [c for c in lines if c.startswith("*label:")] == [
        "*label: remindPick", "*label: remindRetry", "*label: remindSent", "*label: remindStop", "*label: remindStopped",
        "*label: remindShow", "*label: remindPending", "*label: remindOn", "*label: remindEnd"]
    # every *goto of the item lands on one of its own labels
    targets = {c[len("*goto: "):] for c in lines if c.startswith("*goto: ")}
    assert targets <= {c[len("*label: "):] for c in lines if c.startswith("*label:")}
    # a page reached by an answer starts with the marker, so the *back: no before it holds
    for label in ("remindShow", "remindStop"):
        at = lines.index(f"*label: {label}")
        assert lines[at + 1:at + 4] == ["*html", ANCHOR, f"<style>{NAV_HIDE}</style>"], label


def test_reminder_sign_up_is_sent_once_per_form():
    """The page after the email form starts again from its top on a reload. The sign-up call is therefore
    guarded: it runs when a form was asked for (remindAsk, set by the three answers that lead to the form)
    or when the address typed is not the last one sent (the back arrow leads from that page to the form,
    seen on a throwaway copy 2026-12-25: *back: no does nothing on the questions of a *page)."""
    _, body = reminders_item()
    lines = [c for _, c in body]
    for answer in REMIND_TO_THE_FORM:
        i = lines.index(answer)
        assert children_at(body, i) == [">> remindAsk = 1", "*goto: remindPick"], answer
    assert lines.count(">> remindAsk = 1") == len(REMIND_TO_THE_FORM) + 1, "the three answers and the corrected address"
    guard = lines.index("*if: remindAsk = 1")
    assert lines[guard + 1:guard + 3] == [">> remindAsk = 0", ">> remindLastTry = remindEmailTry"], "cleared before the call, so a reload skips it"
    # a corrected address counts as a new form; remindLastTry is only compared once a call has set it
    changed = lines.index("*if: remindAsk = 0")
    assert changed < guard and lines[changed + 1:changed + 3] == ["*if: not (remindEmailTry = remindLastTry)", ">> remindAsk = 1"]
    assert body[changed + 1][0] == body[changed][0] + 1 and body[changed + 2][0] == body[changed][0] + 2
    subscribe = next(i for i, c in enumerate(lines) if '"action" -> "subscribe"' in c)
    assert guard < subscribe and body[subscribe][0] > body[guard][0] + 1, "the call sits inside the guard"
    assert sum('"action" -> "subscribe"' in c for c in lines) == 1
    # the page after the form starts with the marker (its restart point), before the two guards
    assert lines[changed - 3:changed] == ["*html", ANCHOR, f"<style>{NAV_HIDE}</style>"]
    # the answers the server gives are all handled: sent, a message to show, anything else
    assert children_at(body, lines.index("*if: remindOk = 1"))[-1] == "*goto: remindSent"
    assert children_at(body, lines.index("*if: remindOk = 0")) == ["*goto: remindRetry"]
    assert lines[lines.index("*if: remindOk = 0") + 2] == "*question: Reminders can't be set up right now."


def test_each_finished_round_shows_the_time_on_the_task():
    page = section(GT_MAIN, "*label: roundDone", "-- PLAN THE NEXT ROUND")
    assert "{roundMessage}\n\n{progressLine}\n" in page, "its own paragraph under the round message"
    assert '>> progressLine = "Time on this task: {taskMinutes} minutes."' in page
    hint = block_under(page, "*if: taskFinished = 0 and goalMinutes = 0 and roundOfTask = 1")
    assert len(hint) == 1 and "To set a time goal, open More at the top right and choose Track your progress." in hint[0], "said once per task, never asked"
    # the row of icons became the More menu on 2026-12-26: nothing a person reads points at an icon anymore
    for name, text in list(GT_FILES.items()) + [("survey", (ROOT / "guidedtrack" / "Unstuck - tester survey.gt").read_text(encoding="utf-8"))]:
        shown = [content.lower() for _, content in gt_lines(text) if not content.startswith("--")]
        assert not any("clock icon" in line or "bell icon" in line or "icon at the top" in line for line in shown), name
    goal = block_under(page, "*if: taskFinished = 0 and goalMinutes > 0")
    assert any("Goal reached" in l for l in goal) and any("{goalLeft} to go." in l for l in goal)


# ---------------------------------------------------------------- a blank line between paragraphs (Igor 2026-12-24)
@pytest.mark.parametrize("name", GT_FILES)
def test_a_blank_line_between_paragraphs(name):
    """Igor 2026-12-24: "always leave a blank line between paragraphs". Two text lines written one under
    the other would share one paragraph, so the sources never have that."""
    assert adjacent_prose_lines(GT_FILES[name]) == []


def test_paragraphs_on_the_page_are_a_blank_line_apart():
    rule = STYLE[STYLE.index(".program_container .main .text p,\n.program_container .main p {"):]
    assert "margin: 16px 0;" in rule[:rule.index("}")]


# ---------------------------------------------------------------- completion code for testers (Igor 2026-12-29)
CODE_CALL = "*program: Unstuck - tester code"
CODE_LETTERS = "BCDFGHJKMNPQRSTVWXYZ"  # capitals without vowels (no accidental words) and without L
CODE_DIGITS = "23456789"               # no 0 or 1


def code_problems(codes):
    """What is wrong with a list of completion codes: nothing when it holds 100 different codes of 8
    characters, each made only of CODE_LETTERS and CODE_DIGITS and holding some of both."""
    problems = []
    if len(codes) != 100:
        problems.append(f"{len(codes)} codes, not 100")
    if len(set(codes)) != len(codes):
        problems.append("a code is listed twice")
    for code in codes:
        letters = sum(ch in CODE_LETTERS for ch in code)
        digits = sum(ch in CODE_DIGITS for ch in code)
        if len(code) != 8 or letters + digits != len(code):
            problems.append(f"{code}: not 8 characters from the allowed set")
        elif letters == 0 or digits == 0:
            problems.append(f"{code}: letters and numbers are both needed")
    return problems


def test_code_checker_on_hand_made_lists():
    good = [f"{CODE_LETTERS[i // 20]}{CODE_LETTERS[i % 20]}DF2345" for i in range(100)]  # 100 different, by construction
    assert len(set(good)) == 100 and code_problems(good) == []
    assert code_problems(good[:99]) == ["99 codes, not 100"]
    assert code_problems(good[:99] + [good[0]]) == ["a code is listed twice"]
    assert code_problems(good[:99] + ["BCDF234"]) == ["BCDF234: not 8 characters from the allowed set"]
    assert code_problems(good[:99] + ["BCDF2340"]) == ["BCDF2340: not 8 characters from the allowed set"]  # a zero
    assert code_problems(good[:99] + ["BCDE2345"]) == ["BCDE2345: not 8 characters from the allowed set"]  # a vowel
    assert code_problems(good[:99] + ["bcdf2345"]) == ["bcdf2345: not 8 characters from the allowed set"]  # lowercase
    assert code_problems(good[:99] + ["BCDFGHJK"]) == ["BCDFGHJK: letters and numbers are both needed"]
    assert code_problems(good[:99] + ["23456789"]) == ["23456789: letters and numbers are both needed"]


def test_there_are_100_valid_codes_and_the_tool_holds_them_once():
    """The tool picks from this list. The study's survey is Travis's own program and holds a copy
    (Igor 2026-12-30), so nothing here can check that one."""
    assert code_problems(gt_collection(GT_PROOF, "proofCodes")) == []
    assert GT_PROOF.count(">> proofCodes = [") == 1 and ">> proofCodes" not in GT_MAIN
    for code in gt_collection(GT_PROOF, "proofCodes")[:5]:
        assert code not in GT_MAIN, "a code copied into Unstuck.gt"


def test_no_link_parameter_decides_who_gets_a_code():
    """Igor 2026-12-30: no ID in the URL. Anyone who earns the code sees it, and one switch hides it from
    everybody (for the public launch)."""
    for _, content in gt_lines(GT_PROOF) + gt_lines(GT_MAIN):
        assert not re.search(r"\btester\b", content.replace(CODE_CALL, "")), content
    top = [content for indent, content in gt_lines(GT_PROOF) if indent == 0]
    assert top[0].startswith(">> proofCodes = [") and top[1] == ">> proofOn = 1"
    assert "*if: proofOn = 1 and proofRound = 1 and proofAiOk = 1" in top
    assert sum("proofOn" in content for _, content in gt_lines(GT_PROOF)) == 2, "set once, read once"


def test_the_code_needs_a_full_round_and_an_ai_suggestion():
    top = [content for indent, content in gt_lines(GT_PROOF) if indent == 0]
    done = top.index("*if: proofOn = 1 and proofRound = 1 and proofAiOk = 1")
    assert top[done - 1] == ">> proofDone = 0" and block_under(GT_PROOF, top[done]) == [">> proofDone = 1"]
    ai = top.index("*if: proofAi = 1 or proofAiTried = 1 or proofNeedsAi = 0")
    assert top[ai - 1] == ">> proofAiOk = 0" and block_under(GT_PROOF, top[ai]) == [">> proofAiOk = 1"]
    # the AI item is dropped only while the AI is switched off for everyone
    assert block_under(GT_PROOF, "*if: aiEnabled = 0") == [">> proofNeedsAi = 0"]
    assert top[top.index("*if: aiEnabled") - 1] == ">> proofNeedsAi = 1"
    # flags a run does not have yet (0 is truthy in GuidedTrack: the defaults never overwrite a 1)
    for flag in ("proofRound", "proofAi", "proofAiTried"):
        assert block_under(GT_PROOF, f"*if: not {flag}") == [f">> {flag} = 0"]


def test_a_code_is_picked_once_and_kept():
    """Picked only when both items are done and no code is held yet, so a reload, a new task or a Reset
    shows the same one; the time is saved with it."""
    picked = block_under(GT_PROOF, "*if: not proofCode")
    assert picked == [">> proofCodes.shuffle", ">> proofCode = proofCodes[1]", ">> proofAt = calendar::now"]
    assert "*if: not proofCode" in children_at(gt_lines(GT_PROOF), gt_lines(GT_PROOF).index((0, "*if: proofDone = 1")))
    assert GT_PROOF.count(">> proofCode =") == 1 and ">> proofCode" not in GT_MAIN
    reset = block_under(GT_MAIN, "Yes, reset everything")
    assert reset and not any("proof" in line for line in reset), "a Reset keeps the code and what earned it"
    new_task = section(GT_MAIN, "*save: taskName\n", "-- CAUSE")
    assert "proof" not in new_task


def test_nothing_is_shown_until_the_code_is_earned():
    """Everything a person can see sits under the one "proofDone = 1" block, the last thing in the file:
    the style, then the card with the code. No page break, because it is called mid-page."""
    lines = gt_lines(GT_PROOF)
    assert lines.count((0, "*if: proofDone = 1")) == 1 and not any("proofDone = 0" in content and content.startswith("*if") for _, content in lines)
    shown = [content for _, content in lines[lines.index((0, "*if: proofDone = 1")) + 1:]]
    outside = [content for _, content in lines[:lines.index((0, "*if: proofDone = 1"))]]
    assert "*html" not in outside and not any(content.startswith("<") for content in outside)
    assert shown.count("*html") == 2, "the style block, then the card"
    assert "*question" not in " ".join(shown) and "*button" not in " ".join(shown)
    card = shown[len(shown) - shown[::-1].index("*html"):]
    assert card == ['<div class="ut-proof">', '<p class="ut-proof-title">Your completion code</p>',
                    '<p class="ut-proof-code">{proofCode}</p>', "<p>Copy this code and paste it into the survey.</p>", "</div>"]


def test_a_round_counts_once_the_timer_s_end_time_is_behind_on_the_clock():
    """The subprogram works the round out from timerEnds (five seconds of slack), wherever it is called.
    GuidedTrack cannot compare durations, so two points in time are compared."""
    assert block_under(GT_PROOF, "*if: timerEnds") == [">> proofNow = calendar::now + 5.seconds", "*if: proofNow > timerEnds", ">> proofRound = 1"]
    top = [content for indent, content in gt_lines(GT_PROOF) if indent == 0]
    assert top.index("*if: not proofRound") < top.index("*if: timerEnds") < top.index("*if: proofOn = 1 and proofRound = 1 and proofAiOk = 1")
    assert GT_PROOF.count(">> proofRound = 1") == 1
    assert ".to(" not in "\n".join(content for _, content in gt_lines(GT_PROOF) + gt_lines(GT_MAIN)), "a duration cannot be compared"


def test_the_round_does_not_hang_on_a_flag_set_on_time_s_up():
    """Found on the live page, 2026-12-31: GuidedTrack saves variables a few seconds late, so a reload
    right after "Time's up" is answered brings back the countdown page's variables. A flag set on
    "Time's up" was lost that way, and the code with it. So "Unstuck" sets nothing there (it only calls
    the code program), and the end time the subprogram reads is set once, before the countdown page
    starts, and never cleared."""
    assert all("proofRound" not in content and "proofNow" not in content for _, content in gt_lines(GT_MAIN))
    time_up = section(GT_MAIN, "*label: timeUp", "*question: Time's up. How did it go?")
    logic = [content for _, content in gt_lines(time_up) if content.startswith(("*if", "*program", "*for", "*service", ">>"))]
    assert logic == [CODE_CALL], "nothing is set on this page: its one call shows the code"
    assert not any("proof" in line for line in block_under(GT_MAIN, "*question: Time's up. How did it go?"))
    assert GT_MAIN.count(">> timerEnds =") == 1
    start = section(GT_MAIN, "*label: startTimer", "*question: Go do it.")
    assert start.index(">> timerEnds = calendar::now + timerLength") < start.index('<div class="ut-anchor"></div>'), "saved before the countdown page's restart point"


def test_an_ai_suggestion_counts_once_it_is_answered_and_a_failed_request_is_not_held_against_the_tester():
    assert ">> proofAi = 1" in gt_children(GT_MAIN, "Use this step")
    assert ">> proofAi = 1" in gt_children(GT_MAIN, "I'll write my own")
    assert GT_MAIN.count(">> proofAi = 1") == 2
    for state in ("*if: aiState = 2", "*if: aiState = 3"):
        assert block_under(GT_MAIN, state)[1] == ">> proofAiTried = 1", state
    assert GT_MAIN.count(">> proofAiTried = 1") == 2
    # the program only ever sets these flags: the subprogram gives them their defaults, so nothing here reads one that a run may lack
    for _, content in gt_lines(GT_MAIN):
        if "proof" in content and content != CODE_CALL:
            assert content in (">> proofAi = 1", ">> proofAiTried = 1"), content


def test_the_code_is_on_the_five_screens_a_tester_lands_on():
    """The first screen, the step screen, "Time's up", the screen after a finished round and the last
    screen: wherever the second item gets done, the code is on that screen or the next. Never in a menu
    item (NO LOOP IN A MENU ITEM: a *program there can freeze the tab) and never on a countdown page."""
    lines = gt_lines(GT_MAIN)
    calls = [i for i, line in enumerate(lines) if line[1] == CODE_CALL]
    assert len(calls) == 5 and all(lines[i][0] == 0 for i in calls)
    first = section(GT_MAIN, "*label: newTask", "*save: taskName")
    assert first.index("<p class=\"unstuck-sub\">") < first.index(CODE_CALL) < first.index("*question: What are you procrastinating on?")
    assert first.index("*html") < first.index(CODE_CALL), "the first screen still starts with content"
    step = section(GT_MAIN, "*label: askAction", "*question: {actionQuestion}")
    assert step.index("*program: Unstuck - owl") < step.index(CODE_CALL) < step.index("Task: {taskName}")
    after_round = section(GT_MAIN, "*label: roundDone", "-- PLAN THE NEXT ROUND")
    assert after_round.index("{progressLine}") < after_round.index(CODE_CALL)
    last = section(GT_MAIN, "*label: doneForToday", "*header: That's all for today.")
    assert last.index("*program: Unstuck - owl") < last.index(CODE_CALL)
    nav = section(GT_MAIN, "*navigation", "*if: not fast")
    assert CODE_CALL not in nav


def test_the_code_is_on_time_s_up_before_any_answer():
    """Igor's own test run, 2026-12-31: he took the AI's step, sat the round out and stopped on "Time's
    up" with no code, because the code was only on the screens after it. Both items are done when that
    screen appears, so the code is shown there, above the question. The call comes after the page's
    first content (the style block), so the page still restarts there and keeps "no back arrow"."""
    time_up = section(GT_MAIN, "*label: timeUp", "*question: Time's up. How did it go?")
    assert time_up.index("*html") < time_up.index("This round: {action}") < time_up.index(CODE_CALL)
    first_node = next(content for _, content in gt_lines(time_up) if not content.startswith("*label"))
    assert first_node == "*html", "the page starts with content, not with the call"


def test_the_code_is_never_on_a_countdown_page():
    for page_start, page_end in (("*label: startTimer", "*label: timeUp"), ("*label: confirmStep", "*label: startTimer")):
        assert CODE_CALL not in section(GT_MAIN, page_start, page_end)


def test_the_page_makes_the_code_easy_to_copy():
    """GuidedTrack strips scripts, inputs and user-select from a program, and on screens up to 768px its
    own stylesheet switches text selection off inside a program. So the page adds a "Copy code" button
    under the code and a rule, stronger than GuidedTrack's, that lets a click or a tap select it whole."""
    assert "user-select" not in "\n".join(content for _, content in gt_lines(GT_PROOF)), "GuidedTrack would strip it"
    assert "<input" not in GT_PROOF and "<script" not in GT_PROOF
    assert "-webkit-user-select: all !important; user-select: all !important;" in css_rule(".ut-body .program_container .main .ut-proof-code")
    add = COMMUNITY_JS[COMMUNITY_JS.index("function addCopyCode()"):COMMUNITY_JS.index("function copyCode(e)")]
    assert 'document.querySelectorAll(".program_container .main .ut-proof-code")' in add
    assert 'button.type = "button";' in add and 'button.textContent = "Copy code";' in add
    assert 'if (next && next.className === "ut-proof-copy") continue;' in add, "one button per code, however often the page changes"
    copy = COMMUNITY_JS[COMMUNITY_JS.index("function copyCode(e)"):COMMUNITY_JS.index("// ---------------------------------------------------------------- wiring")]
    assert "copyText(button.previousElementSibling.textContent.trim(), " in copy and 'button.textContent = "Copied";' in copy
    assert "pursue(); addCopyCode(); });" in COMMUNITY_JS, "on every change of the program's page"
    assert "syncMenu();\n  addCopyCode();\n" in COMMUNITY_JS, "and once at the start"
    assert ".ut-proof-copy {" in STYLE

