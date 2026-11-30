# adhd_parent coverage (Dani, 390 px main; one full round at 1200 px)

A1 | done | Task typed, button reads "Start" (DOM text is "Submit", label painted via CSS ::after; finding)
A2 | done | Empty box: Start button is disabled, nothing happens, no hint
A3 | done | 476-character task accepted, wraps fine; pushes the step below the fold on the timer page; calendar title cut mid-sentence (findings)
A4 | done | "Found bugs? Please report to info@clearerthinking.org", href mailto:info@clearerthinking.org?subject=Unstuck%20bug
B1 | done | Anxiety
B2 | done | Low motivation
B3 | done | Tiredness
B4 | done | Difficulty focusing (main persona path)
B5 | done | Don't know where to start
B6 | done | Not sure
B7 | done | Back returns to the task screen with the task still in the box
C1 | done | Anxiety via picker -> feelings screen
C2 | done | Low motivation via picker; back from it went to the cause list, not the picker (finding)
C3 | done | Tiredness via picker; first back tap does nothing, second skips the picker (finding)
C4 | done | Difficulty focusing via picker: no back arrow on that screen (finding)
C5 | done | Don't know where to start via picker
C6 | done | "None of these" -> tiny step; back from there does return to the picker
D1 | done | All six presets, each shown as "You wrote: <feeling>" ("wrote" wording finding)
D2 | done | Own feeling with emoji shown correctly
D3 | done | It's a fact
D4 | done | It's a subjective interpretation
D5 | done | Not sure
D6 | done | Breathing timer ran out once; Next pressed early once
D7 | done | "Yes, start the 10-minute timer"
D8 | done | "No..." -> "Start the 10-minute timer"
D9 | done | "No..." -> "Pick a smaller step" (empty box); no "stop for now" on that page (finding)
E1 | done | Slider moved to 8, value bubble shown, Next enabled only after moving
E2 | done | Yes, worth it
E3 | done | Not really sure
E4 | done | Both tips read; "Just 3 minutes" cannot be acted on because the timer page has no early exit (finding)
F1 | done | Nothing ticked -> straight to pick-me-ups ("A few more quick pick-me-ups" though none were done)
F2 | done | Stretch alone, jumping jacks alone, breathing alone
F3 | done | All three in sequence
F4 | done | Stretch Next early; jumping jacks and breathing ran out; reload during a reset moved on to the next one
F5 | done | Pick-me-ups with one ticked and with none
F6 | done | Both answers lead to the tiny step
G1 | done | Ticked some; ticks lost on reload (finding)
G2 | done | None ticked, continues
H1 | done | Screen read, "Okay, I'm ready"; it points to AI even after the cap is used (finding)
I1 | done | Step typed, continues to Ready to start
I2 | done | Empty: Submit enabled, screen silently redraws (finding)
I3 | done | Use this step pre-fills the box correctly
I4 | done | I'll write my own -> box empty (also wipes a previously accepted suggestion)
I5 | done | 4th request: "You've used today's AI suggestions. Describe the step yourself, it works just as well." + OK; button still shown afterwards
I6 | done | Suggest with AI sits under the text box, above Submit (390 and 1200)
J1 | done | Yes, let's go -> timer
J2 | done | Pick a different step -> empty step box
K1 | done | No options during the run; "A few options will appear below once the timer is over."
K2 | done | "Time's up. How did it go?" appears; no task/step shown on it (finding)
K3 | done | I've finished this step
K4 | done | I've finished the whole task -> still offers "Another 10 minutes on this task" (finding)
K5 | done | I got stuck
K6 | done | Pick a different step
K7 | done | Reload restarts the countdown from full length; leaving the site and coming back via browser Back also restarts it (finding)
L1 | done | First stuck: no coaching note
L2 | done | Second stuck on same task: note + link https://www.clearerthinking.org/coaching?utm_source=unstuck&utm_medium=tool&utm_campaign=unstuck_stuck, popup opened there
L3 | done | Empty -> straight to tiny step
L4 | done | Typed text (HTML + emoji) accepted, but never shown or used again (finding)
M1 | done | Tomorrow -> time picker defaults to the current time
M2 | done | Google Calendar: text "Unstuck: <task>", dates 20261201T170900/20261201T171900 (10 min, tomorrow); title cut mid-word for long task
M3 | done | .ics: DTSTART 20261201T170900, DTEND 20261201T171900, SUMMARY "Unstuck: <task>", URL ?src=calendar; lines not folded (finding)
M4 | done | If-then line shown, bookmark link https://programs.clearerthinking.org/unstuck/?src=bookmark (at 1200 px)
M5 | done | Right now -> straight to the next-step screen with "Completed so far"
M6 | done | Not asked again after the next round; BUT also never asked again if you tap back on the time picker or if-then page (high finding)
N1 | done | Another 10 minutes -> next-step screen with "Completed so far" list
N2 | done | Start a different task -> task screen
N3 | done | Stopping -> next step -> "Saved. Next time, start here: ..."; survived leaving the site and reopening the URL
N4 | done | Use that step now pre-fills correctly
N5 | done | Stopping -> Start a different task
O1 | done | Egg -> crack -> hatched -> growing -> feathers -> almost -> fully grown, caption changes each round ("One more round to go" ambiguous)
O2 | done | Full owl after six finished rounds, "Owls grown today: 1"
O3 | done | Hatch a new owl -> new egg, count kept at 1, small owl icon shown; back arrow after hatch does nothing
O4 | done | No stage name under the drawing; captions + 7 dots make sense (first dot = egg)
P1 | done | Back tested on cause, AI suggestion, stuck, time picker, if-then, next-step, picker techniques, hatch pages (findings on picker and plan pages)
P2 | done | Reloaded on cause screen, focus checklist, AI suggestion (same suggestion kept, no extra AI call), timer, time's up, plan question, full owl, reset timer
P3 | done | <b>hi</b>, <i>ugh</i> and emoji shown literally/correctly everywhere
P4 | done | Only error: "play() failed because the user didn't interact with the document first" after reloading on/after the time's-up page
