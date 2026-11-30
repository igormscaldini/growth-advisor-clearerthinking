"""Guards Unstuck: the web prototype (unstuck/index.html) and its GuidedTrack version
(guidedtrack/Unstuck.gt + guidedtrack/Unstuck - owl.gt).

Three groups:
- GuidedTrack source checks for mistakes that either do not compile or fail silently
  (found while building it: *service inside *click, {variables} next to <style>, the
  audio file extension).
- The two versions carry the same copy; these tests keep them in step.
- The web prototype's flow, driven in a real browser when Playwright and Chrome are
  available (skipped otherwise, e.g. in CI), plus the proxy's own Node tests.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = (ROOT / "unstuck" / "index.html").read_text(encoding="utf-8")
GT_MAIN = (ROOT / "guidedtrack" / "Unstuck.gt").read_text(encoding="utf-8")
GT_OWL = (ROOT / "guidedtrack" / "Unstuck - owl.gt").read_text(encoding="utf-8")
GT_FILES = {"Unstuck.gt": GT_MAIN, "Unstuck - owl.gt": GT_OWL}
NODE = shutil.which("node")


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


def js_array(name):
    body = re.search(r"var %s = \[(.*?)\];" % re.escape(name), WEB, flags=re.S).group(1)
    return re.findall(r'"([^"]*)"', body)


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


# ---------- helper self-checks on hand-made input ----------
def test_helpers_on_a_tiny_program():
    tiny = "*question: Pick\n\t*tip: a tip\n\tOne\n\t\t>> x = 1\n\tTwo\n-- note\n*html\n\t<p>{x}</p>\nAfter"
    assert gt_lines(tiny)[0] == (0, "*question: Pick")
    assert (2, ">> x = 1") in gt_lines(tiny)
    assert all(not content.startswith("--") for _, content in gt_lines(tiny))
    assert gt_options(tiny, "*question: Pick") == ["One", "Two"]
    assert html_blocks(tiny) == ["\t<p>{x}</p>"]
    assert gt_collection('>> things = ["a", "b c"]', "things") == ["a", "b c"]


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
    assert found == 1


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
    assert 'class="uo s{owlStage}"' in GT_OWL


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


# Review 2026-11-11, back arrow: GuidedTrack's back arrow does not cancel a running countdown,
# so the question shown just before every countdown page (and the timer itself) has *back: no.
QUESTIONS_BEFORE_A_COUNTDOWN = [
    "*question: {fearReflection}",                       # -> inhale
    "*question: Take one deep inhale",                   # inhale -> the step (no way back onto it)
    "*question: Which quick resets will you do?",        # tiredness choice -> first picked timer
    "*question: Stand up, stretch",                      # stretch -> jumping jacks / breathing
    "*question: Do jumping jacks",                       # jumping jacks -> breathing / checklist
    "*question: Sit down and breathe fast",              # breathing -> checklist
    "*question: You can start on the task even though",  # -> timer
    "*question: What would you like to do?",             # -> timer
    "*question: Ready to start?",                        # -> timer
    "*question: Go do it.",                              # timer -> round done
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
    after_cause = section(GT_MAIN, '>> cause = "unsure"', '*if: cause = "fear"')
    assert 'class="ut-anchor"' in after_cause
    confirm = section(GT_MAIN, "*label: confirmStep", "*program: Unstuck - owl")
    assert 'class="ut-anchor"' in confirm
    tiredness = section(GT_MAIN, "*save: fatigueActivities", "*if: pickedStretch > 0")
    assert tiredness.index('class="ut-anchor"') < tiredness.index(">> pickedStretch")
    for timer_block in ("*if: pickedJacks > 0", "*if: pickedBreathing > 0"):
        before = GT_MAIN[:GT_MAIN.index(timer_block)].rstrip().splitlines()[-1].strip()
        assert before == '<div class="ut-anchor"></div>', timer_block
    timer = section(GT_MAIN, ">> roundPending = 1", "*question: Go do it.")
    assert timer.index('class="ut-anchor"') < timer.index("*program: Unstuck - owl")


def test_a_round_is_credited_once():
    timer = section(GT_MAIN, ">> owlMessages.shuffle", "*question: Go do it.")
    # set before the page's restart point (the marker), so a revisit or reload skips it
    assert timer.index(">> roundPending = 1") < timer.index('class="ut-anchor"')
    credit = block_under(GT_MAIN, "*if: roundPending = 1")
    for line in (">> roundPending = 0", ">> stepsDone.add(action)", ">> owlStage = owlStage + 1",
                 "*audio: https://programs.clearerthinking.org/unstuck/chime.mp3"):
        assert line in credit, line
    assert GT_MAIN.count(">> stepsDone.add(action)") == 1
    timer_q = block_under(GT_MAIN, "*question: Go do it.")
    i = timer_q.index("Pick a different step")
    assert timer_q[i + 1:i + 3] == [">> roundPending = 0", "*goto: askAction"]


def test_task_finished_resets_every_round():
    timer = section(GT_MAIN, ">> owlMessages.shuffle", "*question: Go do it.")
    assert ">> taskFinished = 0" in timer
    assert ">> taskFinished = 0" in gt_children(GT_MAIN, "I've finished this step")


def test_a_new_task_resets_only_after_it_is_entered():
    """So 'Start a different task' then the back arrow keeps the previous task's steps."""
    task_q = GT_MAIN.index("*save: taskName")
    reset = GT_MAIN.index(">> stepsDone = []")
    assert GT_MAIN.index("*label: newTask") < task_q < reset < GT_MAIN.index("*label: pickCause")


def test_ai_request_runs_once_per_click_and_is_capped():
    click = block_under(GT_MAIN, "*click")
    assert click == [">> aiRequested = 1", "*goto: aiSuggest"]
    ai = section(GT_MAIN, "*label: aiSuggest", "*goto: askAction\n")
    assert ai.splitlines()[1].strip() == "*header: Suggest with AI", "the page must start with content"
    guarded = block_under(GT_MAIN, "*if: aiRequested = 1")
    assert any(l.startswith("*service: unstuckSuggest") for l in guarded)
    assert guarded[0] == ">> aiRequested = 0"
    assert "*if: aiCallsToday >= aiDailyLimit" in guarded
    assert '*send: {"task" -> taskName, "previousActions" -> stepsDone, "clientId" -> aiClientId}' in guarded
    assert re.search(r"^>> aiEnabled = 1$", GT_MAIN, flags=re.M)
    assert "*component" in block_under(GT_MAIN, "*if: aiEnabled = 1")


def test_ai_errors_are_readable_and_worded_the_same_in_both_versions():
    assert "{aiError" not in GT_MAIN and ">> aiError = it" not in GT_MAIN
    messages = [
        "Lots of AI suggestions were asked for in a short time, so they are paused for now. Try again later, or just describe the step yourself.",
        "AI suggestions are switched off right now. Describe the step yourself, it works just as well.",
        "The AI can't work with this task description (it may be too long). Describe the step yourself, or start a new task with a shorter description.",
        "Couldn't get a suggestion right now. Try again, or just describe it yourself.",
    ]
    for m in messages:
        assert m in GT_MAIN and m in WEB, m


def test_ai_suggestion_prefills_an_editable_step():
    assert "*default: actionDefault" in gt_children(GT_MAIN, "*question: {actionQuestion}")
    assert ">> actionDefault = aiSuggestion" in gt_children(GT_MAIN, "Use this step")


@pytest.mark.parametrize("name", GT_FILES)
def test_typed_and_ai_text_never_goes_inside_html(name):
    """*html is not escaped, so text that looks like a tag would vanish."""
    for block in html_blocks(GT_FILES[name]):
        for var in ("{taskName}", "{action}", "{fearFeeling}", "{aiSuggestion}", "{doneStep}"):
            assert var not in block, (var, block.strip()[:80])


def test_owl_count_resets_by_date_in_the_subprogram_only():
    assert "*if: not (owlsDate = owlToday)" in GT_OWL
    assert ">> owlsGrownToday = 0" in block_under(GT_OWL, "*if: not (owlsDate = owlToday)")
    assert "owlsDate = todayDate" not in GT_MAIN, "one place resets the daily owl count"
    assert ">> owlFullDate = calendar::date" in GT_MAIN


def test_fast_mode_shortens_every_timer():
    for name in ("timerLength", "stretchLength", "breathLength", "inhaleLength"):
        assert len(re.findall(r">> %s = \d+\.(?:seconds|minutes)" % name, GT_MAIN)) == 2, name
        assert f"*countdown: {name}" in GT_MAIN


# ---------- the two versions say the same thing ----------
def test_owl_stage_names_and_captions_match():
    assert gt_collection(GT_OWL, "owlLabels") == js_array("OWL_STAGES")
    assert gt_collection(GT_OWL, "owlCaptions") == js_array("OWL_CAPTIONS")


def test_encouragement_messages_match():
    assert gt_collection(GT_MAIN, "owlMessages") == js_array("MESSAGES")


def test_causes_match():
    causes = re.search(r"var CAUSES = \[(.*?)\n  \];", WEB, flags=re.S).group(1)
    web = [m[1] for m in re.findall(r"label:\s*(['\"])(.*?)\1", causes)]
    # GuidedTrack has no link under the cards, so "Maybe this isn't procrastination" is its last option.
    assert gt_options(GT_MAIN, "*question: What's keeping you stuck right now?") == web + ["Maybe this isn't procrastination"]
    assert web == ["Anxiety", "Low motivation", "Tiredness", "Difficulty focusing", "Don't know where to start", "Not sure"]
    assert "Maybe this isn't procrastination" in WEB


def test_anxiety_presets_match():
    assert gt_options(GT_MAIN, "*question: Briefly describe what you're feeling") == js_array("FEAR_PRESETS")


def test_checklists_match():
    def web_items(prefix):
        return re.findall(r'id="%s\d"[^>]*>\s*<span>(.*?)</span>' % prefix, WEB)

    fatigue = gt_options(GT_MAIN, "*question: A few more quick pick-me-ups.")
    focusing = gt_options(GT_MAIN, "*question: What will you do before you start?")
    assert fatigue == web_items("fatigueCheck") and len(fatigue) == 3
    assert focusing == web_items("distractionCheck") and len(focusing) == 5


# ---------- Travis's review (2026-10-23), static side ----------
def test_no_one_minute_promise_and_no_water_warning():
    for text in (WEB, GT_MAIN):
        assert "one-minute" not in text
        assert "near water" not in text
        assert "stay seated" in text


def test_motivation_technique_does_not_ask_for_the_tiny_step():
    web_block = WEB[WEB.index('id="step-technique-motivation"'):WEB.index('id="step-technique-fatigue"')]
    assert "tiny step" not in web_block and "<textarea" not in web_block
    gt_start = GT_MAIN.index('*if: cause = "motivation"')
    gt_block = GT_MAIN[gt_start:GT_MAIN.index('*if: cause = "fatigue"')]
    assert "tiny step" not in gt_block
    assert GT_MAIN.count("What's one tiny step you could take right now") == 1


def test_tiredness_offers_three_timed_resets_to_pick_from():
    """Spencer 18 + Igor 2026-11-30: any of stretch, jumping jacks, energetic breathing, or none."""
    web_choices = re.findall(r'id="fatigueActivity\d"[^>]*><span>(.*?)</span>', WEB)
    gt_choices = gt_options(GT_MAIN, "*question: Which quick resets will you do?")
    assert gt_choices == web_choices == [
        "Quick stretch (60 seconds)", "Jumping jacks (30 seconds)", "Energetic breathing, seated (30 seconds)"]
    acts = re.search(r"var FATIGUE_ACTIVITIES = \[(.*?)\n  \];", WEB, flags=re.S).group(1)
    web_msgs = re.findall(r'message: "(.*?)"', acts)
    gt_block = section(GT_MAIN, '*if: cause = "fatigue"', '*if: cause = "distraction"')
    assert gt_block.count("*countdown:") == 3
    for msg in web_msgs:
        assert "*question: " + msg in gt_block
    for choice in gt_choices:  # each choice is counted under its exact text
        assert 'fatigueActivities.count("%s")' % choice in gt_block


def test_not_sure_offers_every_technique_in_both_versions():
    """Spencer 26: 'Not sure' asks which technique would help most."""
    body = re.search(r"var UNSURE_OPTIONS = \[(.*?)\n  \];", WEB, flags=re.S).group(1)
    web = re.findall(r"key: '(\w+)', label: (['\"])(.*?)\2, desc: (['\"])(.*?)\4", body)
    web = [(k, None, label, desc) for k, _, label, _, desc in web]
    expected = ["%s: %s%s" % (label, desc[0].lower(), desc[1:]) for _, _, label, desc in web]
    question = "*question: Which of these do you think would help most now?"
    options = gt_options(GT_MAIN, question)
    assert options[:-1] == expected
    assert options[-1] == "None of these, go straight to a tiny step."
    assert [k for k, _, _, _ in web] == ["fear", "motivation", "fatigue", "distraction", "uncertain"]
    picker = section(GT_MAIN, question, "-- TECHNIQUE: ANXIETY OR FEAR")
    assert re.findall(r'>> cause = "(\w+)"', picker) == [k for k, _, _, _ in web]


def test_spencer_wording_fixes():
    for text in (WEB, GT_MAIN):
        assert "Fear of the unknown" not in text and "Fear of bad news" in text
        assert "thoughts we haven't questioned yet" not in text
        assert "Some outcomes really can go badly." in text
        for old in ("Lack of motivation:", "Mental fatigue:", "Distractions:"):
            assert old not in text


def test_ai_error_says_to_try_again():
    assert "Try again, or just describe it yourself." in WEB
    assert "Try again, or just describe it yourself." in GT_MAIN


# ---------- the proxy's own tests ----------
@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_suggest_api_node_tests_pass():
    result = subprocess.run([NODE, "--test"], cwd=ROOT / "unstuck" / "unstuck-suggest-api",
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]


# ---------- the web prototype in a real browser ----------
@pytest.fixture(scope="module")
def page():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="chrome")
        except Exception as exc:  # Chrome is not installed (e.g. CI)
            pytest.skip(f"Chrome is not available: {exc}")
        pg = browser.new_page(viewport={"width": 1100, "height": 900})
        pg.errors = []
        pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        yield pg
        browser.close()


def _open(page, route_body=None, route_status=200):
    page.unroute("**/api/suggest")
    if route_body is not None:
        page.route("**/api/suggest", lambda r: r.fulfill(
            status=route_status, content_type="application/json", body=route_body,
            headers={"Access-Control-Allow-Origin": "*"}))
    page.goto((ROOT / "unstuck" / "index.html").as_uri() + "?fast=1")
    page.evaluate("localStorage.clear()")
    page.reload()


def _step(page):
    return page.evaluate("document.querySelector('.step.active').id")


def test_browser_task_comes_first_then_cause_then_technique(page):
    _open(page)
    assert _step(page) == "step-task"
    page.fill("#taskInput", "Write the quarterly report")
    page.click("#taskContinue")
    assert _step(page) == "step-cause"
    assert "Write the quarterly report" in page.inner_text("#causeTaskRecap")

    page.click(".cause-card:nth-child(2)")  # Low motivation
    assert _step(page) == "step-technique-motivation"
    assert "Write the quarterly report" in page.inner_text("#motivationTaskRecap")
    assert "imagine this task is already done" in page.inner_text("#motivationStage1")
    page.click("#motivationStage1Continue")
    page.click("#motivationWorthChips .chip")
    page.click("#motivationStage2Continue")
    assert _step(page) == "step-action"
    assert page.inner_text("#actionTitle").startswith("What's one tiny step")
    page.click("#actionBack")
    assert _step(page) == "step-cause"

    page.click(".cause-card:nth-child(6)")  # Not sure opens the technique picker
    assert _step(page) == "step-unsure"
    assert page.locator("#unsureList .unsure-option").count() == 5
    page.click("#unsureList .unsure-option:nth-child(4)")  # Difficulty focusing
    assert _step(page) == "step-technique-distraction"
    page.click("#distractionBack")
    page.click(".cause-card:nth-child(6)")
    page.click("#unsureSkip")
    assert _step(page) == "step-action"
    assert page.errors == []


def test_browser_tiredness_runs_only_the_picked_resets_then_a_checklist(page):
    _open(page)
    page.fill("#taskInput", "Clean the garage")
    page.click("#taskContinue")
    page.click(".cause-card:nth-child(3)")
    assert page.is_visible("#fatigueChoiceStage") and page.is_hidden("#fatigueTimerStage")
    page.check("#fatigueActivity2")  # jumping jacks
    page.check("#fatigueActivity3")  # breathing
    page.click("#fatigueChoiceNext")
    assert "jumping jacks" in page.inner_text("#fatigueMsg")
    assert page.is_hidden("#fatigueStretchIllustrations")
    page.click("#fatigueSkipTimer")
    assert "breathe fast" in page.inner_text("#fatigueMsg")
    assert page.is_hidden("#fatigueChecklistStage")
    page.click("#fatigueSkipTimer")
    assert page.is_visible("#fatigueChecklistStage") and page.is_hidden("#fatigueTimerStage")
    assert page.locator("#fatigueChecklistStage input[type=checkbox]").count() == 3
    page.click("#fatigueChecklistNext")  # nothing ticked: the items are optional
    page.click("#fatigueFeelChips .chip")
    assert _step(page) == "step-action"

    # Picking nothing goes straight to the checklist; the stretch shows its drawings.
    page.click("#actionBack")
    page.click(".cause-card:nth-child(3)")
    assert not page.is_checked("#fatigueActivity2")
    page.click("#fatigueChoiceNext")
    assert page.is_visible("#fatigueChecklistStage") and page.is_hidden("#fatigueTimerStage")
    page.click("#fatigueBack")
    page.click(".cause-card:nth-child(3)")
    page.check("#fatigueActivity1")
    page.click("#fatigueChoiceNext")
    assert "stretch" in page.inner_text("#fatigueMsg")
    assert page.is_visible("#fatigueStretchIllustrations")
    assert page.errors == []


def test_browser_owl_grows_in_seven_distinct_stages_and_can_be_hatched_again(page):
    _open(page)
    page.fill("#taskInput", "Study for the exam")
    page.click("#taskContinue")
    page.click(".cause-card:nth-child(6)")
    page.click("#unsureSkip")
    drawings = []
    for stage in range(7):
        drawings.append(page.get_attribute("#owlSvgHolder img", "src"))
        assert page.evaluate("document.querySelector('#owlSvgHolder img').naturalWidth") > 0, "owl image missing"
        assert page.is_visible("#hatchNewOwl") == (stage == 6)
        if stage == 6:
            break
        page.fill("#actionInput", f"step {stage}")
        page.click("#actionContinue")
        page.click("#confirmStart")
        page.click("#timerSkip")
        assert _step(page) == "step-cycledone"
        page.click("#cycleContinue")
    assert [d.rsplit("/", 1)[-1] for d in drawings] == [f"owl-{n}.svg" for n in range(1, 8)]

    assert page.inner_text("#owlShelf").startswith("Owls grown today: 1")
    page.click("#hatchNewOwl")
    assert page.inner_text("#owlStageLabel").strip().lower() == "egg"
    assert page.inner_text("#owlShelf").startswith("Owls grown today: 1")
    assert page.is_hidden("#hatchNewOwl")
    assert page.errors == []


def test_browser_ai_suggestion_fills_the_step_and_failure_says_try_again(page):
    _open(page, '{"suggestion": "Open the doc and write three bullet points.", "tooBroad": false}')
    page.fill("#taskInput", "Write the report")
    page.click("#taskContinue")
    page.click(".cause-card:nth-child(6)")
    page.click("#unsureSkip")
    page.click("#aiSuggestBtn")
    page.wait_for_function("document.getElementById('actionInput').value.length > 0")
    assert page.input_value("#actionInput") == "Open the doc and write three bullet points."
    assert page.is_enabled("#actionContinue")

    expected = {
        502: "Couldn't get a suggestion right now. Try again, or just describe it yourself.",
        429: "Lots of AI suggestions were asked for in a short time, so they are paused for now. Try again later, or just describe the step yourself.",
        401: "AI suggestions are switched off right now. Describe the step yourself, it works just as well.",
        400: "The AI can't work with this task description (it may be too long). Describe the step yourself, or start a new task with a shorter description.",
    }
    for status, message in expected.items():
        _open(page, '{"error": "AI suggestion failed (Gemini 503 UNAVAILABLE)"}', status)
        page.fill("#taskInput", "Write the report")
        page.click("#taskContinue")
        page.click(".cause-card:nth-child(6)")
        page.click("#unsureSkip")
        page.click("#aiSuggestBtn")
        page.wait_for_selector("#aiErrorNote", state="visible")
        assert page.inner_text("#aiErrorNote") == message, status


def test_browser_too_broad_note_does_not_send_people_to_the_back_button(page):
    _open(page, '{"suggestion": "Open your task list and pick the first item.", "tooBroad": true}')
    page.fill("#taskInput", "work")
    page.click("#taskContinue")
    page.click(".cause-card:nth-child(6)")
    page.click("#unsureSkip")
    page.click("#aiSuggestBtn")
    page.wait_for_selector("#tooBroadNotice", state="visible")
    note = page.inner_text("#tooBroadNotice")
    assert "back" not in note.lower() and "edit" in note


def test_browser_reload_resumes_at_the_technique_before_the_first_round(page):
    _open(page)
    page.fill("#taskInput", "Call the landlord")
    page.click("#taskContinue")
    page.click(".cause-card:nth-child(1)")  # anxiety
    page.reload()
    assert _step(page) == "step-cause"
    assert "Call the landlord" in page.inner_text("#causeTaskRecap")
    page.click(".cause-card:nth-child(6)")
    page.click("#unsureSkip")
    page.fill("#actionInput", "Find the number")
    page.click("#actionContinue")
    page.click("#confirmStart")
    page.click("#timerSkip")
    page.reload()  # after a finished round the next step comes straight up
    assert _step(page) == "step-action"
    assert page.inner_text("#actionTitle").startswith("What's the next easy thing")


def test_browser_owl_panel_appears_only_from_the_step_screen(page):
    _open(page)
    hidden = lambda: "no-owl" in page.get_attribute(".layout", "class")
    assert hidden()  # task screen
    page.fill("#taskInput", "Write the report")
    page.click("#taskContinue")
    assert hidden()  # cause screen
    page.click(".cause-card:nth-child(2)")
    assert hidden()  # technique
    page.click("#motivationStage1Continue")
    page.click("#motivationWorthChips .chip")
    page.click("#motivationStage2Continue")
    assert not hidden()  # tiny step


def test_browser_an_owl_grown_yesterday_does_not_count_today(page):
    _open(page)
    page.evaluate("""() => {
        const d = new Date(); d.setDate(d.getDate() - 1);
        localStorage.setItem('unstuck_totalCycles', '6');
        localStorage.setItem('unstuck_owlFullDate', d.getFullYear() + '-' + (d.getMonth() + 1) + '-' + d.getDate());
    }""")
    page.reload()
    page.fill("#taskInput", "Write the report")
    page.click("#taskContinue")
    page.click(".cause-card:nth-child(6)")
    page.click("#unsureSkip")
    assert page.is_visible("#hatchNewOwl")
    assert page.is_hidden("#owlShelf")
    page.click("#hatchNewOwl")
    assert page.is_hidden("#owlShelf"), "hatching yesterday's owl does not add to today's count"


# ---------- Spencer's procrastination workshop (2026-11-24), applied 2026-11-30 ----------
COACH_LINK = "https://www.clearerthinking.org/coaching?utm_source=unstuck&amp;utm_medium=tool&amp;utm_campaign=unstuck_stuck"
SHARED_LINES = [
    # don't know where to start (uncertainty)
    "A foggy task gets clearer once the first step is concrete. Picture the very first physical action, like opening the file or writing one sentence.",
    "Still unsure? Ask someone who has done this kind of task, or tap Suggest with AI on the next screen and judge its ideas yourself.",
    # low motivation (unpleasantness)
    "Just 3 minutes: give yourself permission to stop after 3 minutes. Once you've started, you'll often keep going.",
    "Temptation bundling: pair the task with something you enjoy, like a favorite drink or playlist.",
    # anxiety (unhook)
    'If the thought comes back, try saying to yourself: "I\'m having the thought that..." It\'s a thought, not an order, and you can start anyway.',
    # ten minutes is enough
    "Only have 10 minutes? That's enough for one tiny step.",
    # got stuck
    "Explain it: describe what has you stuck below, as if to someone who knows nothing about the task. Many people find that explaining it is enough to get unstuck.",
    "Brainstorm: list ideas for 3 minutes without judging them, then pick one.",
    "Ask: talk to someone who has done this kind of task, or use Suggest with AI on the next screen.",
    "Stuck on this kind of task again and again? A coach can help you work out why it keeps happening and build the skills to get past it. Clearer Thinking offers paid coaching:",
    # stopping for now
    "Before you go: what's the very next step on this task?",
    "Write it down while it's fresh, so starting again is easy. It will be waiting here as your next step.",
    # is it really procrastination?
    "Putting something off isn't always procrastination. It probably isn't if:",
    "You have more on your plate each week than you can realistically get done. That's overload, and trying harder won't fix it.",
]


@pytest.mark.parametrize("line", SHARED_LINES)
def test_workshop_lines_are_in_both_versions(line):
    assert line in WEB, line
    assert line in GT_MAIN, line


def test_coaching_note_only_from_the_second_stuck_and_tagged():
    assert WEB.count(COACH_LINK) == 1 and GT_MAIN.count(COACH_LINK) == 1
    stuck = section(GT_MAIN, "*label: gotStuck", "*goto: askAction")
    assert stuck.index("*if: stuckCount > 1") < stuck.index(COACH_LINK)
    assert "state.stuckCount >= 2" in WEB


def test_stuck_and_stopping_are_wired_in_guidedtrack():
    timer_options = gt_options(GT_MAIN, "*question: Go do it.")
    assert "I got stuck" in timer_options
    stuck_branch = section(GT_MAIN, "\tI got stuck", "\tPick a different step")
    assert ">> roundPending = 0" in stuck_branch and "*goto: gotStuck" in stuck_branch
    assert GT_MAIN.count("*goto: stopping") == 2  # both round-done menus
    assert ">> stuckCount = 0" in section(GT_MAIN, "*save: taskName", "*label: pickCause")
    assert ">> nextNote = \"\"" in section(GT_MAIN, "*save: taskName", "*label: pickCause")


def test_browser_dont_know_where_to_start_and_not_procrastination(page):
    _open(page)
    page.fill("#taskInput", "Plan the offsite")
    page.click("#taskContinue")
    page.click(".cause-card:nth-child(5)")  # Don't know where to start
    assert _step(page) == "step-technique-uncertain"
    page.click("#uncertainContinue")
    assert _step(page) == "step-action" and page.is_visible("#aiSuggestBtn")
    page.click("#actionBack")
    page.click("#notProcLink")
    assert _step(page) == "step-notproc"
    page.click("#notProcBack")
    assert _step(page) == "step-cause"
    page.click("#notProcLink")
    page.click("#notProcNewTask")
    assert _step(page) == "step-task"
    assert page.errors == []


def test_browser_got_stuck_shows_coaching_the_second_time(page):
    _open(page)
    page.fill("#taskInput", "Write the grant report")
    page.click("#taskContinue")
    page.click(".cause-card:nth-child(6)")
    page.click("#unsureSkip")
    page.fill("#actionInput", "Draft the budget table")
    page.click("#actionContinue")
    page.click("#confirmStart")
    page.click("#gotStuck")
    assert _step(page) == "step-stuck"
    assert page.is_hidden("#stuckCoachNote")
    assert page.evaluate("localStorage.getItem('unstuck_totalCycles')") in (None, "0")  # not credited
    page.click("#stuckContinue")
    assert _step(page) == "step-action"
    page.fill("#actionInput", "List the budget lines")
    page.click("#actionContinue")
    page.click("#confirmStart")
    page.click("#gotStuck")
    assert page.is_visible("#stuckCoachNote")
    assert page.errors == []


def test_browser_stopping_saves_the_next_step_for_once(page):
    _open(page)
    page.fill("#taskInput", "Clean the garage")
    page.click("#taskContinue")
    page.click(".cause-card:nth-child(6)")
    page.click("#unsureSkip")
    page.fill("#actionInput", "Clear one shelf")
    page.click("#actionContinue")
    page.click("#confirmStart")
    page.click("#timerSkip")
    page.click("#cycleStop")
    assert _step(page) == "step-stopping"
    page.fill("#nextNoteInput", "Sort the paint cans")
    page.click("#stoppingSave")
    assert "Sort the paint cans" in page.inner_text("#nextNoteShown")
    page.reload()  # a return visit finds the note as the next step
    assert _step(page) == "step-action"
    assert page.input_value("#actionInput") == "Sort the paint cans"
    page.click("#actionContinue")
    page.click("#confirmStart")
    page.click("#timerSkip")
    page.click("#cycleContinue")
    assert page.input_value("#actionInput") == ""  # used once
    assert page.errors == []


def test_owl_and_cause_images_exist_and_are_the_same_in_both_versions():
    """The web prototype loads assets/owl-N.svg and assets/cause-<key>.svg; the GuidedTrack
    version loads the same files from programs.clearerthinking.org/unstuck/img/ (copied there
    by unstuck/sync_host.sh). One sheet-splitting script makes them all."""
    assets = ROOT / "unstuck" / "assets"
    for n in range(1, 8):
        assert (assets / f"owl-{n}.svg").exists()
        assert f"/unstuck/img/owl-{n}.svg" in GT_OWL
    icons = ["anxiety", "motivation", "fatigue", "distraction", "uncertain", "unsure"]
    for key in icons:
        assert (assets / f"cause-{key}.svg").exists()
        assert f"/unstuck/img/cause-{key}.svg" in GT_MAIN
    causes = section(WEB, "var CAUSES = [", "\n  ];")
    web_icons = re.findall(r"icon: 'assets/cause-(\w+)\.svg'", causes)
    # the GT cause page keys its icons by answer position: same order as the web cards
    gt_icons = re.findall(r"nth-child\((\d)\)::before \{ background-image: url\([^)]*cause-(\w+)\.svg", GT_MAIN)
    assert web_icons == [k for _, k in gt_icons] == icons
    assert [int(n) for n, _ in gt_icons] == list(range(1, 7))
