# entrepreneur (Lucia) coverage: 3 runs at 1200 px (runs 1 and 3) and 1 full run at 390 px (run 2)

A1 | done | "Write the About page for my ceramics shop website", button reads Start
A2 | done | Start greyed out when empty; whitespace-only enables it but submitting does nothing (stays)
A3 | done | 355- and 310-character tasks display fine and wrap; long task breaks calendar only through & and # (entrepreneur-18)
A4 | done | href mailto:info@clearerthinking.org?subject=Unstuck%20bug
B1 | done | Anxiety (direct, and via picker)
B2 | done | Low motivation
B3 | done | Tiredness
B4 | done | Difficulty focusing
B5 | done | Don't know where to start
B6 | done | Not sure
B7 | done | back arrow returns to the task screen with the task kept in the box
C1 | done | Anxiety technique via picker
C2 | done | Low motivation technique via picker (390 px)
C3 | done | Tiredness technique via picker (390 px); exposes back-arrow-on-timer bug (entrepreneur-11)
C4 | done | Difficulty focusing technique via picker (390 px)
C5 | done | Don't know where to start technique via picker
C6 | done | "None of these, go straight to a tiny step." goes straight to tiny step
D1 | done | all six presets over runs 1 and 3 (failing, judged, not good enough, mistake, bad news, outcome); one click only selects, Next needed (entrepreneur-13)
D2 | done | own feeling typed, echoed as "You wrote: ..."
D3 | done | It's a fact
D4 | done | It's a subjective interpretation
D5 | done | Not sure
D6 | done | ran out once (run 1), Next early once (run 3)
D7 | done | Yes, start the 10-minute timer
D8 | done | No... then Start the 10-minute timer
D9 | done | No... then Pick a smaller step (box empty, new step asked)
E1 | done | slider at 0.85 (9) and 0.1; Next disabled until the slider is moved (entrepreneur-4); score never used (entrepreneur-12)
E2 | done | Yes, worth it
E3 | done | Not really sure
E4 | done | both tips read; "Just 3 minutes" conflicts with fixed 10-minute timer (entrepreneur-21)
F1 | done | nothing ticked, continues to pick-me-ups
F2 | done | jumping jacks alone, stretch alone, breathing alone
F3 | done | all three in sequence
F4 | done | ran out (jumping jacks, breathing), Next early (stretch); no orphan jump on the normal path
F5 | done | some ticked (run 1), none ticked (run 2)
F6 | done | both answers
G1 | done | two items ticked (390 px)
G2 | done | none ticked
H1 | done | screen read, Okay, I'm ready
I1 | done | step typed (also with emoji + <b>hi</b>, shown literally)
I2 | done | empty box: Submit looks active, nothing happens, no message (entrepreneur-2)
I3 | done | Use this step pre-fills the box (after ~1 s)
I4 | done | I'll write my own clears the box, including text I had typed (entrepreneur-1)
I5 | done | 4th press: "You've used today's AI suggestions. Describe the step yourself, it works just as well." + OK
I6 | done | Suggest with AI sits under the text box, above Submit
J1 | done | Yes, let's go
J2 | done | Pick a different step (box cleared, back arrow hidden)
K1 | done | no options during timer; "A few options will appear below once the timer is over."
K2 | done | Time's up. How did it go? (chime audio element present; tab title does not change)
K3 | done | I've finished this step
K4 | done | I've finished the whole task (still offers "Another 10 minutes on this task", entrepreneur-7)
K5 | done | I got stuck (several times)
K6 | done | Pick a different step after the timer (box empty)
K7 | done | reload restarts the timer from the top (entrepreneur-6)
L1 | done | first stuck on a task: no coaching note (checked on two different tasks)
L2 | done | second stuck on same task: coaching note, href https://www.clearerthinking.org/coaching?utm_source=unstuck&utm_medium=tool&utm_campaign=unstuck_stuck, popup opened there
L3 | done | empty "What has you stuck?" accepted (optional)
L4 | done | typed text (with <i> and emoji) accepted, then never used (entrepreneur-8)
M1 | done | Tomorrow > time picker (no typing, 1-minute steps, entrepreneur-17)
M2 | done | Google: title "Unstuck: <task>", 20261201T100000/20261201T101000 (10 min, floating local time), via Google sign-in page in a fresh profile
M3 | done | .ics: DTSTART:20261201T100000, DTEND:20261201T101000, SUMMARY:Unstuck: <task>, VALARM at start; with & or # in the task the title is truncated (entrepreneur-18)
M4 | done | if-then line shown; bookmark link https://programs.clearerthinking.org/unstuck/?src=bookmark
M5 | done | Right now goes straight to the next tiny step (390 px)
M6 | done | not asked again after later rounds in the same run (all three runs)
N1 | done | another 10 minutes, skips the cause question
N2 | done | Start a different task returns to the task screen
N3 | done | stopping > next step > "Saved. Next time, start here: ..."; survives reload and a return visit; once saved an EMPTY step (entrepreneur-19); empty submit gives no message (entrepreneur-16)
N4 | done | Use that step now pre-fills the box
N5 | done | stopping > Start a different task
O1 | done | egg, crack, hatched, feathers, almost fully grown, fully grown captions with dots advancing each finished round
O2 | done | full owl in run 1 (1200) and run 2 (390)
O3 | done | Hatch a new owl resets the egg; Owls grown today: 1 shown, but back arrow afterwards double counts it to 2 (entrepreneur-5)
O4 | done | no stage name under the drawing; caption and dots consistent; 7th round on a full owl is ignored (entrepreneur-14)
P1 | done | arrows used on cause screen, technique pages, tiny step, What now; missing on pick-me-ups and on Getting unstuck; present on a reset countdown via the picker (bug, entrepreneur-11); back from a technique skips the Not sure picker; back can walk into the previous task's What now page
P2 | done | reloads on timer, Saved screen, tiny-step screen (and Saved after return visit): state kept except the timer restarts
P3 | done | <b>hi</b>, <i>ugh</i>, emoji shown literally and correctly on page; in calendar the emoji survives, & and # break the link
P4 | done | no page errors reported by the driver in any run
