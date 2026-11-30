# skeptic (Theo) coverage

Four runs: run 1 at 1200 px (anxiety, low motivation, tiredness, full owl), run 2 at 390 px (Not sure picker, anxiety, AI, Right now, difficulty focusing), run 3 at 1200 px (don't know where to start, calendar with special characters, all tiredness variants, presets, second owl, picker options), run 4 at 1200 px (Next time I catch myself).

A1 | done | Button reads "Start"; HTML/script/emoji/quotes/& task shown escaped, no script ran
A2 | done | Empty: button disabled. Spaces only: nothing happens and no message (skeptic-7)
A3 | done | 2,000-char task accepted and echoed in full everywhere (skeptic-6)
A4 | done | href mailto:info@clearerthinking.org?subject=Unstuck%20bug
B1 | done | Anxiety
B2 | done | Low motivation
B3 | done | Tiredness
B4 | done | Difficulty focusing (390 px)
B5 | done | Don't know where to start
B6 | done | Not sure
B7 | done | Back arrow returns to the task box (box empty, not prefilled)
C1 | done | Anxiety technique
C2 | done | Low motivation technique
C3 | done | Tiredness technique
C4 | done | Difficulty focusing technique (back arrow from it is a no-op first, skeptic-15)
C5 | done | Don't know where to start technique (same back-arrow issue)
C6 | done | None of these -> tiny step
D1 | done | All six presets (failing, judged, not good enough, mistake, bad news, outcome); "You wrote:" wording (skeptic-16)
D2 | done | Own feeling with HTML + emoji, escaped correctly
D3 | done | It's a fact
D4 | done | Subjective interpretation
D5 | done | Not sure (non-sequitur line, skeptic-17)
D6 | done | Ran out once (run 1), Next early once (run 2)
D7 | done | Yes, start the 10-minute timer
D8 | done | No -> Start the 10-minute timer
D9 | done | No -> Pick a smaller step (returns to tiny-step screen, box empty)
E1 | done | Slider required before Next; value 0.9 and 0.3 used, value never used later (skeptic-17)
E2 | done | Yes, worth it
E3 | done | Not really sure
E4 | done | Both tips read; 3-minute tip vs 10-minute timer (skeptic-5)
F1 | done | Nothing ticked -> pick-me-ups
F2 | done | Stretch alone, jumping jacks alone, breathing alone
F3 | done | All three in sequence
F4 | done | Stretch ran out; jumping jacks Next early (no orphan-timer jump on careful retest)
F5 | done | None ticked (run 1), two ticked (run 3)
F6 | done | Both answers; question asked even when nothing was done (skeptic-10)
G1 | done | Two items ticked
G2 | done | None ticked
H1 | done | Read, Okay I'm ready
I1 | done | Step with HTML/emoji typed, escaped in "Next 10 minutes" and "Completed so far"
I2 | done | Empty and spaces-only: Submit looks enabled, nothing happens, no message (skeptic-7)
I3 | done | Use this step pre-fills the box
I4 | done | I'll write my own empties the box, including text I typed before pressing AI (skeptic-1)
I5 | done | 4th press shows "You've used today's AI suggestions. Describe the step yourself, it works just as well." (claim, skeptic-4); typed text lost (skeptic-1). Reload on AI page keeps the same suggestion (no extra call)
I6 | done | Under the text box, above Submit, at both widths
J1 | done | Yes, let's go
J2 | done | Pick a different step (box empty, previous step not prefilled)
K1 | done | No options during timer; "A few options will appear below once the timer is over"; no back arrow on the timer
K2 | done | "Time's up. How did it go?" appears
K3 | done | I've finished this step
K4 | done | I've finished the whole task, then "Another 10 minutes on this task" still offered (skeptic-2)
K5 | done | I got stuck
K6 | done | Pick a different step
K7 | done | Reload restarts the countdown from full (skeptic-3); reload on Time's up stays there, play() page error (skeptic-8)
L1 | done | First stuck on the garage task: no coaching note
L2 | done | Second stuck on same task: note shown, link https://www.clearerthinking.org/coaching?utm_source=unstuck&utm_medium=tool&utm_campaign=unstuck_stuck, target _blank, opened fine
L3 | done | Empty -> tiny-step screen
L4 | done | Typed HTML/emoji, accepted, never used again (skeptic-9)
M1 | done | Time picker defaults to the current local time (4:55 PM)
M2 | done | Google: title "Unstuck: <task>", 20261201T165500/20261201T170500 (10 min), floating local time
M3 | done | .ics DTSTART 20261201T165500, DTEND 20261201T170500 (10 min), SUMMARY ok, commas/semicolons escaped; '&' in a task truncates the title in both links (skeptic-13)
M4 | done | If-then line shown; bookmark link https://programs.clearerthinking.org/unstuck/?src=bookmark
M5 | done | Right now goes straight to "What's the next easy thing..."
M6 | done | Not asked again in the same run (checked in runs 1, 2, 3)
N1 | done | Another 10 minutes -> "Completed so far" + next-step box
N2 | done | Start a different task -> task box
N3 | done | Stopping -> step saved -> "Saved. Next time, start here: ..." (HTML shown as text); survives reload
N4 | done | Use that step now pre-fills the box
N5 | done | Stopping -> Start a different task
O1 | done | Egg -> crack -> hatched -> growing -> feathers -> full
O2 | done | Full owl after six finished rounds (twice)
O3 | done | Hatch a new owl works; "Owls grown today: 1"; leftover "Nice work" line under the new egg (skeptic-12); one lost hatch when clicking fast (skeptic-18)
O4 | done | No stage name under the drawing; caption + 7 dots (first dot = egg) make sense
P1 | done | Inconsistent / no-op back arrows (skeptic-11, skeptic-15); none on timers. Tried double-crediting via reload and back arrow after a credited round, on Time's up, at full owl and after hatching: no double credit found
P2 | done | Reloaded on timer, round-credited page, Time's up, Saved, AI suggestion, full owl
P3 | done | HTML, script tags, img onerror, quotes, &, emoji in task, feeling, step, stuck note, saved step: all shown as text, no script ran (no security finding)
P4 | done | Only page error: "play() failed because the user didn't interact with the document first" after reload on Time's up (skeptic-8)
