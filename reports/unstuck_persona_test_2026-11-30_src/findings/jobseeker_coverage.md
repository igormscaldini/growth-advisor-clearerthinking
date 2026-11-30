# jobseeker (Sam) coverage

Runs: run 1 at 390 px (anxiety, low motivation, tiredness, focus, don't know where to start, full owl); run 2 at 390 px (Not sure picker, own feeling, resets, M4); run 3 at 1200 px (every preset feeling, Not sure fact answer, AI step, M5).

A1 | done | Button reads "Start" (visually; real text "Submit")
A2 | done | Button greyed out when empty, no message
A3 | done | 400-char task with <b>hi</b> and emoji shown in full, escaped; kept after back arrow
A4 | done | mailto:info@clearerthinking.org?subject=Unstuck%20bug
B1 | done | Anxiety
B2 | done | Low motivation
B3 | done | Tiredness
B4 | done | Difficulty focusing
B5 | done | Don't know where to start
B6 | done | Not sure
B7 | done | Back returns to task screen with text kept
C1 | done | Anxiety technique
C2 | done | Low motivation technique
C3 | done | Tiredness technique (back arrow shown on its countdown: finding)
C4 | done | Difficulty focusing technique
C5 | done | Don't know where to start technique
C6 | done | None of these -> straight to tiny step
D1 | done | All six presets (via back arrow in the 1200 run); preset needs a second tap on Next (finding)
D2 | done | Own feeling with <3 and emoji, shown escaped
D3 | done | It's a fact ("Then the worry makes sense")
D4 | done | Subjective interpretation ("Exactly." finding)
D5 | done | Not sure
D6 | done | Ran out once, Next early once; no orphan jump
D7 | done | Yes, start the 10-minute timer
D8 | done | No -> Start the 10-minute timer (no exit offered: finding)
D9 | done | No -> Pick a smaller step (box empty, previous step not shown)
E1 | done | Slider 0.3 and 0.9; Next disabled until moved
E2 | done | Yes, worth it
E3 | done | Not really sure
E4 | done | Both tips shown on both answers
F1 | done | Nothing ticked -> straight to pick-me-ups
F2 | done | Stretch alone, jumping jacks alone, breathing alone
F3 | done | All three, run in sequence
F4 | done | Ran out on several; Next early on stretch
F5 | done | One ticked and none ticked
F6 | done | Both answers
G1 | done | Two items ticked
G2 | done | None ticked
H1 | done | Read, "Okay, I'm ready"
I1 | done | Typed step (with emoji and <i> tags, shown escaped)
I2 | done | Empty: Submit does nothing, no message (finding)
I3 | done | Use this step pre-fills the box
I4 | done | I'll write my own -> empty box (also erases a saved step: finding)
I5 | done | Cap message after 3: "You've used today's AI suggestions. Describe the step yourself, it works just as well."
I6 | done | Under the text box, above Submit
J1 | done | Yes, let's go
J2 | done | Pick a different step -> empty tiny-step box
K1 | done | No options during timer; "A few options will appear below once the timer is over."
K2 | done | "Time's up. How did it go?"
K3 | done | Finished this step
K4 | done | Finished the whole task (still offers "Another 10 minutes on this task": finding)
K5 | done | I got stuck
K6 | done | Pick a different step
K7 | done | Reload restarts the countdown from full (finding); back arrow on Time's up also restarts it
L1 | done | First stuck on a task: no coaching note
L2 | done | Second stuck on same task: note shown; popup opens www.clearerthinking.org/coaching?utm_source=unstuck&utm_medium=tool&utm_campaign=unstuck_stuck
L3 | done | Empty accepted
L4 | done | Typed reason accepted (never reflected back)
M1 | done | Time picker, default accepted
M2 | done | Google Calendar: title "Unstuck: <task>", 20261201T165600/20261201T170600 (10 min); Google sign-in wall in headless browser
M3 | done | .ics: DTSTART 20261201T165600, DTEND 20261201T170600 (floating local time), SUMMARY "Unstuck: <task>"; button overflows card at 390 px (finding)
M4 | done | If-then line shown; bookmark link https://programs.clearerthinking.org/unstuck/?src=bookmark, same tab (finding)
M5 | done | Right now -> straight to next tiny step
M6 | done | Not asked again in later rounds of the same run
N1 | done | Another 10 minutes -> "Completed so far" list shown
N2 | done | Start a different task
N3 | done | Stopping -> next step -> "Saved. Next time, start here: ..." (empty step not allowed)
N4 | done | Use that step now pre-fills
N5 | done | Stopping -> Start a different task
O1 | done | egg -> crack -> hatched -> growing -> feathers -> almost grown -> fully grown
O2 | done | Full owl after six rounds in run 1 (and again in run 2)
O3 | done | Hatch a new owl resets dots, "Owls grown today: 1", mini owl icon
O4 | done | No stage name under the drawing; captions and 7 dots (egg + 6 rounds) consistent
P1 | done | Arrow tested on cause screen, feeling picker, fact question, worth-it question, Time's up (restarts timer), tiny step (cap loop), countdown via Not sure (should not be there)
P2 | done | Reloaded on cause screen, timer page, Saved screen: state kept except timer restarts
P3 | done | HTML and emoji shown literally in task, feeling, step
P4 | done | No page errors reported in any run
