# nurse (Grace, night-shift ICU nurse): coverage
Main width 390 (two runs), plus one full run at 1200.

A1 | done | Task typed, button reads "Start", goes to the cause screen
A2 | done | Empty box: Start disabled. Spaces only: Start enabled but does nothing, no message (nurse-1)
A3 | done | 391-character task with emoji and <b>tags</b>: accepted, shown in full and escaped, layout fine at 390
A4 | done | Footer "Found bugs? Please report to info@clearerthinking.org", href mailto:info@clearerthinking.org?subject=Unstuck%20bug (not sent)
B1 | done | Anxiety (direct and via Not sure)
B2 | done | Low motivation
B3 | done | Tiredness (many times, both widths)
B4 | done | Difficulty focusing
B5 | done | Don't know where to start
B6 | done | Not sure
B7 | done | Back arrow returns to the task screen with the task still filled in
C1 | done | Anxiety via picker -> anxiety feeling screen
C2 | done | Low motivation via picker
C3 | done | Tiredness via picker; back arrow there is broken (nurse-19). Picker text says "fast breathing" (relevant to nurse-9)
C4 | done | Difficulty focusing via picker
C5 | done | Don't know where to start via picker
C6 | done | "None of these" goes straight to the tiny-step screen
D1 | done | All six presets used over the runs; "You wrote:" shown for presets (nurse-22)
D2 | done | Own feeling with emoji and <b> tags, shown escaped
D3 | done | It's a fact ("Then the worry makes sense..."); owl card then says "just a thought, not a fact" (nurse-20)
D4 | done | Subjective interpretation
D5 | done | Not sure
D6 | done | Breathing ran out once (auto-advance), Next early once (no orphan-timer jump afterwards)
D7 | done | Yes, start the 10-minute timer
D8 | done | No... then Start the 10-minute timer (no way to actually stop, nurse-21)
D9 | done | No... then Pick a smaller step -> tiny-step screen
E1 | done | Slider moved (Next disabled until moved, "Slide to answer" tooltip)
E2 | done | Yes, worth it (cheers even at 2/10, nurse-17)
E3 | done | Not really sure
E4 | done | Both tips read; 3-minute tip conflicts with the 10-minute timer (nurse-16)
F1 | done | Nothing ticked -> straight to pick-me-ups ("A few MORE", nurse-14)
F2 | done | Stretch alone, jumping jacks alone, breathing alone; wording judged in nurse-9, -10, -12, -13
F3 | done | All three in a row at 390 and 1200; traced: stretch -> jumping jacks -> breathing -> pick-me-ups; no "1 of 3", no cue (nurse-24)
F4 | done | Stretch ran out (auto-advance); Next early on stretch, jumping jacks and breathing (each works, no orphan jump). Reload during a reset runs ALL three resets (nurse-25)
F5 | done | Pick-me-ups with two ticked and with none; no back arrow there (nurse-15)
F6 | done | Both answers lead to the identical screen (nurse-11)
G1 | done | Ticked two items. "Put your phone in another room" on a phone (nurse-18)
G2 | done | None ticked, continues fine
H1 | done | Read, "Okay, I'm ready" -> tiny step
I1 | done | Step with emoji and HTML typed and shown escaped on the Ready screen
I2 | done | Empty: Submit looks active but does nothing, no message (nurse-2)
I3 | done | Use this step pre-fills the box (checked the textarea value)
I4 | done | I'll write my own -> empty box
I5 | done | 4th request shows "You've used today's AI suggestions..."; button stays visible (nurse-4); suggestions not tiny (nurse-3); cap resets with a fresh browser profile
I6 | done | Suggest with AI sits under the text box, above Submit (390 and 1200)
J1 | done | Yes, let's go
J2 | done | Pick a different step -> empty tiny-step box
K1 | done | No options during the timer; "A few options will appear below once the timer is over."
K2 | done | "Time's up. How did it go?" appears with four options
K3 | done | I've finished this step
K4 | done | I've finished the whole task ("That task is done" + "Another 10 minutes on this task", nurse-8)
K5 | done | I got stuck
K6 | done | Pick a different step -> tiny-step screen with the completed list
K7 | done | Reload during the timer restarts it from full length (nurse-5); options still appear at the end
L1 | done | First stuck on the sepsis task: no coaching note
L2 | done | Second stuck on the same task: coaching note, href https://www.clearerthinking.org/coaching?utm_source=unstuck&utm_medium=tool&utm_campaign=unstuck_stuck, popup opened there
L3 | done | Empty: continues to the next-step screen
L4 | done | Typed a reason with emoji and <br>; continues (text not echoed anywhere)
M1 | done | Tomorrow -> time picker (default = current time, 04:55 PM)
M2 | done | Google Calendar popup: title "Unstuck: Sepsis CE module for my license renewal", 20261201T165500/20261201T170500 (10 minutes); headless browser lands on the Google sign-in page with that continue URL
M3 | done | .ics: DTSTART 20261201T165500, DTEND 20261201T170500, SUMMARY "Unstuck: Sepsis CE module for my license renewal", alarm at start
M4 | done | If-then line shown; bookmark link https://programs.clearerthinking.org/unstuck/?src=bookmark; back arrow loses the question (nurse-26), mobile wording (nurse-27)
M5 | done | Right now -> straight to the next tiny-step screen (1200 run)
M6 | done | Not asked again after later rounds, after both "Tomorrow" and "Right now"
N1 | done | Another 10 minutes -> next tiny-step screen with "Completed so far", no cause question
N2 | done | Start a different task -> task screen (used many times)
N3 | done | Stopping -> wrote next step -> "Saved. Next time, start here: ..." (no ending offered, nurse-7)
N4 | done | Use that step now pre-fills the saved step
N5 | done | Stopping -> Start a different task -> task screen
O1 | done | Captions: starting to crack / It hatched / Growing fast / Getting its feathers / Almost fully grown / Fully grown
O2 | done | Full owl after six finished rounds in one run
O3 | done | Hatch a new owl -> egg, "Owls grown today: 1"; later 2
O4 | done | No stage name under the drawing; caption + dots make sense (7 dots = egg + 6 rounds)
P1 | done | Arrows: cause screen OK; Tiredness via picker broken (nurse-19); pick-me-ups missing (nurse-15); if-then screen (nurse-26); commit question back returns to tiny step with step kept; none on timers (correct)
P2 | done | Reloaded on cause screen, timer (nurse-5), pick-me-ups, Saved screen, anxiety breathing, tiredness reset (nurse-25)
P3 | done | <b>, <i>, <br> and emoji in task, feeling, step and stuck box all shown as literal text, no injection
P4 | done | No page errors reported by the driver in any run; server log clean
