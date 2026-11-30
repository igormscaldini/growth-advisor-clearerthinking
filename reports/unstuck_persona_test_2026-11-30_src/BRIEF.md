# Unstuck usability test: brief for every tester agent

You are testing **Unstuck**, a free procrastination tool by Clearer Thinking (a not-for-profit),
live at https://programs.clearerthinking.org/unstuck/ . It runs a GuidedTrack program in the
page. You use it in character as the person described in your own instructions, and you report
every bug and every moment of confusion.

## Rules
- Use ONLY the driver: `PY=".../.venv/bin/python"` (path given in your instructions), then
  `$PY drive.py --agent <your-id> [--width N] start|do|look|stop` from this folder
  (`personas/`). Read the docstring at the top of `drive.py` for every action. One browser page
  stays open between calls, exactly like a person's tab.
- The driver always opens `?fast=1&src=qa`: timers are short (main timer 20 s, others 3-5 s),
  the AI button allows only 3 suggestions per run per day, and the run is tagged as a test.
  Short timers and the 3-suggestion cap are test settings, NOT bugs.
- Never change anything anywhere: no code, no git, no GuidedTrack edits, no emails, no forms
  other than this tool. Do not open other sites except the links the tool itself gives you.
- `start` begins a brand-new run (fresh browser profile). Start a new run whenever you need a
  clean slate (for example to test "first time today" behaviour again).
- Stay in character for WHAT you type and HOW you judge clarity, but be systematic about
  coverage. Your persona's reactions ("I don't understand what X means") are findings too.
- Take a screenshot (`{"screenshot": "name"}`) whenever something looks wrong, and look at it
  with your Read tool: layout problems only show in pictures.
- Test at BOTH widths unless your instructions say otherwise: most paths at your main width,
  plus one full round at the other (`start` again with `--width 390` or `--width 1200`).

## Coverage checklist: you must do EVERY item at least once
Mark each item covered in your coverage file as you go (format below). If an item is
impossible to reach, say why: that is a finding.

**A. Task screen**
A1 type a task and press the button (it should read "Start") · A2 press the button with the box empty · A3 a very long task (300+ characters) · A4 the footer "Found bugs?" link (check its href only, do not send email)

**B. "What's keeping you stuck right now?"** — B1..B6 pick each of the six causes at least once over your runs (Anxiety, Low motivation, Tiredness, Difficulty focusing, Don't know where to start, Not sure) · B7 use the back arrow from this screen

**C. "Not sure" picker** — C1..C5 each of its five techniques · C6 "None of these, go straight to a tiny step."

**D. Anxiety path** — D1 each of the six preset feelings at least once over your runs · D2 type your own feeling (the free-text option) · D3..D5 each of the three fact/interpretation answers · D6 the breathing timer: let it run out once, and once press Next early · D7 the commit question: "Yes, start the 10-minute timer" · D8 "No, I'm going to keep avoiding it" then "Start the 10-minute timer" · D9 "No..." then "Pick a smaller step"

**E. Low motivation** — E1 move the slider and continue · E2 "Yes, worth it" · E3 "Not really sure" · E4 read both tips (Just 3 minutes, temptation bundling)

**F. Tiredness** — F1 tick nothing, continue · F2 each reset alone (stretch, jumping jacks, breathing) · F3 all three · F4 let a reset timer run out, and press Next early on another · F5 the pick-me-ups checklist with some ticked and with none · F6 both answers to "Are you feeling a little better...?"

**G. Difficulty focusing** — G1 tick some items · G2 tick none

**H. Don't know where to start** — H1 read the screen, "Okay, I'm ready"

**I. The tiny-step screen** — I1 type a step and continue · I2 continue with the box empty · I3 "Suggest with AI" then "Use this step" (check it pre-fills) · I4 "Suggest with AI" then "I'll write my own" · I5 use it until the cap message appears (3 per run in test mode) and read the message · I6 check where "Suggest with AI" sits (should be under the text box)

**J. Ready to start? (non-anxiety)** — J1 "Yes, let's go" · J2 "Pick a different step"

**K. Timer** — K1 confirm NO options are shown while it runs and the wording says they will appear · K2 let it run out; the options page appears ("Time's up. How did it go?") · K3..K6 each option: "I've finished this step", "I've finished the whole task", "I got stuck", "Pick a different step" · K7 reload the page while the timer runs and report what happens

**L. Got stuck** — L1 first time on a task: no coaching note · L2 second time on the SAME task: the paid-coaching note and its link (check href, open it with popup_click once) · L3 leave "What has you stuck?" empty · L4 type something in it

**M. After a finished round: "When will you use Unstuck next?"** (asked once per run per day)
M1 "Tomorrow, at a time I pick" → time picker → M2 "Add to Google Calendar" (popup_click: check the event title, date, 10-minute length) → M3 the .ics link (download_click: check DTSTART/DTEND/SUMMARY) · M4 "Next time I catch myself putting something off" (read the if-then line, check the bookmark link) · M5 "Right now" (should go straight to the next step) · M6 confirm it is NOT asked again after the next round in the same run

**N. "What now?"** — N1 "What's next? Another 10 minutes on this task" · N2 "Start a different task" · N3 "I'm stopping for now" → write a next step → "Saved..." → N4 "Use that step now" (check pre-fill) · N5 "I'm stopping for now" → "Start a different task"

**O. The owl** — O1 watch it change after each finished round · O2 reach the full owl (six finished rounds in one run) · O3 "🥚 Hatch a new owl" and check "Owls grown today" · O4 the stage name must NOT be shown under the drawing; the caption and dots should make sense

**P. Navigation and robustness** — P1 the back arrow wherever it appears (report pages where it should or should not be) · P2 reload on at least three different screens · P3 anything typed that looks like HTML (e.g. `<b>hi</b>`) or emoji shows correctly · P4 any console/page errors the driver reports

## What to write (both files in `personas/findings/`)
1. `<your-id>.json`: a list of findings, each
   `{"id": "<your-id>-1", "type": "bug" | "confusion" | "suggestion", "severity": "high" | "medium" | "low", "where": "screen or step", "steps": "exact steps to reproduce", "expected": "...", "actual": "...", "persona_voice": "one sentence as your character", "screenshot": "path or null"}`.
   high = blocks or breaks the flow, loses data, or misleads; medium = clearly wrong or confusing but recoverable; low = polish.
2. `<your-id>_coverage.md`: one line per checklist item: `A1 | done | short note` (or `blocked | why`).

Write findings as you go (update the JSON file after each discovery), so nothing is lost.
You are done only when EVERY checklist item is `done` or `blocked` with a reason. Then
`stop` your browser and reply with: the number of findings by type and severity, the three
most important findings in one line each, and any checklist item you could not complete.
