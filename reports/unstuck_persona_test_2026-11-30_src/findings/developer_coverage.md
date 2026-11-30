A1 | done | Start button (label "Start") moves on to "What's keeping you stuck" (1200 and 390)
A2 | done | Empty: Start greyed out and disabled. Whitespace-only: Start enabled but silently rejected (developer-3)
A3 | done | 424- and 380-character tasks kept in full, wrap cleanly at 1200 and 390
A4 | done | href mailto:info@clearerthinking.org?subject=Unstuck%20bug, under "Found bugs? Please report to"
B1 | done | Anxiety (direct and via Not sure)
B2 | done | Low motivation
B3 | done | Tiredness
B4 | done | Difficulty focusing
B5 | done | Don't know where to start
B6 | done | Not sure
B7 | done | Back goes to the task screen with the task still filled in
C1 | done | Anxiety technique
C2 | done | Low motivation technique
C3 | done | Tiredness technique
C4 | done | Difficulty focusing technique (back arrow bug from here, developer-10)
C5 | done | Don't know where to start technique (same back arrow bug)
C6 | done | "None of these" goes straight to the tiny-step screen
D1 | done | All six preset feelings, each shown back as "You wrote: ..." (wording, developer-13)
D2 | done | Own feeling with HTML and emoji, escaped correctly
D3 | done | It's a fact
D4 | done | It's a subjective interpretation
D5 | done | Not sure
D6 | done | Ran out once (moves to the tiny-step screen); Next early once
D7 | done | Yes, start the 10-minute timer
D8 | done | No... then Start the 10-minute timer (no exit option, developer-9)
D9 | done | No... then Pick a smaller step (box empty, back on the step screen)
E1 | done | Next disabled until the slider moves; shows the value (4, 9); the value is never used afterwards
E2 | done | Yes, worth it
E3 | done | Not really sure
E4 | done | Both tips read; "Just 3 minutes" conflicts with the locked 10-minute timer (developer-8)
F1 | done | Nothing ticked, continue
F2 | done | Stretch alone, jumping jacks alone, breathing alone
F3 | done | All three run in sequence, each with its own timer
F4 | done | Stretch timer ran out; jumping jacks Next early; no orphan-timer jump afterwards
F5 | done | Some ticked and none ticked
F6 | done | Both answers ("feeling better?" asked even after doing nothing, developer-14)
G1 | done | Two ticked (hover shows a fake tick, developer-6)
G2 | done | None ticked
H1 | done | Read the screen, "Okay, I'm ready"
I1 | done | Typed step continues to "Ready to start?"
I2 | done | Empty Submit does nothing and shows no message (developer-3)
I3 | done | "Use this step" fills the box with the suggestion
I4 | done | "I'll write my own" empties the box and loses my draft (developer-1)
I5 | done | 4th click: "You've used today's AI suggestions. Describe the step yourself, it works just as well." + OK (developer-4)
I6 | done | Sits under the text box, above Submit (1200 and 390)
J1 | done | Yes, let's go
J2 | done | Pick a different step: back to the step screen, box empty
K1 | done | No options while it runs; "A few options will appear below once the timer is over"
K2 | done | "Time's up. How did it go?" with four options (on a new page, not "below")
K3 | done | I've finished this step
K4 | done | I've finished the whole task (still offers "another 10 minutes on this task", developer-5)
K5 | done | I got stuck
K6 | done | Pick a different step
K7 | done | Reload mid-timer keeps the countdown (18 s became 13 s) and ends normally
L1 | done | First stuck on the task: no coaching note
L2 | done | Second stuck on the same task: note shown; href www.clearerthinking.org/coaching?utm_source=unstuck&utm_medium=tool&utm_campaign=unstuck_stuck; popup opened it
L3 | done | Empty continues to the step screen
L4 | done | Typed text (with HTML/emoji) accepted but never used (developer-7)
M1 | done | Time picker, default = current time, 12-hour with AM/PM
M2 | done | Google: title "Unstuck: <task>", 20261201T165500/20261201T170500 (10 min, floating local time), lands on the Google sign-in because the profile is fresh
M3 | done | .ics: DTSTART 20261201T165500, DTEND 20261201T170500, SUMMARY "Unstuck: <task>", alarm at start, floating local time
M4 | done | If-then line "If I notice I'm putting something off, then I open Unstuck and do one round."; bookmark link https://programs.clearerthinking.org/unstuck/?src=bookmark (back arrow there, developer-18)
M5 | done | "Right now" goes straight to the next-step screen
M6 | done | Not asked again after later rounds in the same run
N1 | done | Another 10 minutes: step screen with "Completed so far"
N2 | done | Start a different task: empty task screen
N3 | done | Stopping, next step written, "Saved. Next time, start here: ..." (no ending screen, developer-12)
N4 | done | "Use that step now" fills the box with the saved step
N5 | done | Stopping, then "Start a different task"
O1 | done | Changes each round: egg, crack, hatched, growing, feathers, almost grown, full; dots fill one per round
O2 | done | Full owl after six finished rounds, "Owls grown today: 1", then 2 on a second owl
O3 | done | Hatch a new owl: new egg, count kept (useless back arrow after it, developer-11)
O4 | done | No stage name under the drawing; captions and 7 dots make sense (stage 5 and 6 look almost the same, developer-15)
P1 | done | Works on most screens; broken via Not sure (developer-10), dead after hatching (developer-11), loses the if-then screen (developer-18); not shown on timer, Time's up, or What now pages
P2 | done | Reloaded on the timer, the Saved screen, the step screen and the anxiety "Not sure" screen: state kept every time
P3 | done | `<b>hi</b>`, `<i>x</i>`, emoji, & and quotes shown as literal text everywhere (task, step, feeling, Completed list)
P4 | done | page_errors_so_far was empty in every call; no console errors reported
Widths | done | Main paths at 1200; at 390, a full round (long task, DKWS, AI, timer, finish, if-then, stuck twice with coaching) plus Not sure -> Anxiety -> Right now. No overflow or overlaps
