# Unstuck: every path walked, what broke and what is unclear

## In short

- Four testers walked every path of the live tool in a real browser, on desktop and at phone width: all six causes, every answer of every question, the timer, the owl through a full hatch, Track your progress, Reset, the icons, reloads, the back arrow and returning after a break. 34 sessions with shortened timers, plus runs with the real 10-minute timer.
- **Two serious bugs.** The first is older than today's changes: reloading the page during a round, or leaving the tab and coming back, sent the person to the first screen when the timer ended. The round was lost. On a phone this is the normal way to use the tool, because a tab left alone for ten minutes is often reloaded on return.
- **The second came in with the Track your progress screen I built today, and it was live until the fix was published on December 25:** open the tracker, press "Back to Unstuck", reload, open it again, press "Back to Unstuck", and the tab freezes (100% of a processor core, 1 to 2 GB of memory). Reopening the tab freezes it again; the ways out are the back arrow four times or Reset.
- Both come from GuidedTrack quirks around the navigation menu, each reproduced in a program of about 20 lines. Unstuck needs that menu (the page's icons click its items), so the program now works around both.
- Fifteen program fixes are written, covered by tests, verified on a private copy of the program, and live since December 25. Ten more findings were left open on December 24. On your yes of December 25: the eight page fixes are live (pull request 24, merged that evening on your word), the repeating AI suggestion is fixed and live, and the oversized AI step was dropped as agreed. The Reminders menu item was rebuilt and is live too.
- 15 scored suggestions for clearer wording follow the bug tables. None of them has been applied.

<div class="state" markdown="1">

**State, updated 2026-12-25, 10:15pm (São Paulo):** everything is live. Nothing from the walk waits for you except the 15 wording suggestions, which you set aside.

1. **Live: the program.** Published to GuidedTrack 39188 twice on December 25, on your approval each time: at about 8:10pm the fifteen fixes of the walk, at about 8:50pm the AI change and the rebuilt Reminders item. The live source equals the repository line for line (1,526 lines, 1,687 tests passing).
2. **Live: the suggestion server.** Deployed to production at 8:49pm.
3. **Live: the eight page fixes.** Pull request 24 of the team's repository, merged at 10:12pm on your word, live about a minute later: <https://github.com/willfind/clearer-thinking-programs-static/pull/24>. Only Unstuck's five files changed; the two leftover preview addresses were removed from the program's allowed pages afterwards.

**Checked on the live page after the first publish**, with shortened timers and the run tagged as a test:

- The freeze sequence (clock, "Back to Unstuck", reload, clock, "Back to Unstuck", then the same with the round arrow and "No, keep everything"): no freeze, and the flow went on.
- The clock and round-arrow icons are hidden while the tracker is open and during the countdown; they come back afterwards.
- A reload in the middle of a round: the timer showed the time left and ended on "Time's up. How did it go?". The round counted once and the tracker showed 10 minutes with the finished step.
- The AI line: after the third suggestion the button was gone and the page said "You've used today's AI suggestions. Describe the step yourself, it works just as well."

**Checked on the live page after the second publish:**

- Three AI suggestions in a row for the task "writing the quarterly report for my team" were three different actions: "Write a rough outline with four main sections you want to include in the report.", then "Write a short paragraph summarizing the team's main achievements this quarter.", then "List five key projects or tasks your team worked on this quarter with one bullet point each." Before the change the second and third were rewordings of the first.
- Reminders, opened the way the bell icon would open it: the offer, the email form, the server's answer ("Email reminders aren't available yet."), "Try again", "Never mind" and "No thanks", with a reload on every screen. No freeze, and every way out returned to the page the person came from.
- The tracker, Reset and a reload in the middle of a round again: same results as after the first publish.

**Not checked on the live page, because the reminder server answers "not available yet" to everyone:** the Reminders screens for a sign-up that went through, a pending confirmation, reminders that are on, and stopping them. They were walked on a private copy of the program with stand-ins for the server's answers (four sequences, a reload on every screen): no freeze, a reload after the form does not send the confirmation email again, and a corrected address sends it to the new one. The first real sign-up after reminder emails are switched on is still worth watching.

**Checked on the live page after the merge**, at desktop width and at 390px:

- A 150-character link as the task: page width 390 of 390 on the first question, the checkbox page, during the countdown and on "Time's up".
- Hover on the first question: gray outline, white background. Checkbox page: boxes inside their rows, a ticked row turns blue.
- The "Other" box: same width, outline and corners as the answers above it. The tip: 16px under its question.
- Share box: shows `programs.clearerthinking.org/unstuck/`, "Copy link" copies the tracked link alone, and the box closes when an answer is picked and when a timer ends.
- Calendar file: longest line 75 bytes, same content as before once unfolded; the Google Calendar link still redirects correctly.
- Three other programs' pages still answer normally.

**For the Positly test:** nothing known stands in the way.

</div>

## How it was tested

Each tester drove Chrome through `https://programs.clearerthinking.org/unstuck/` with `?fast=1&src=qa` (20-second rounds, runs tagged as tests in the export), reading every page and trying reloads, the back arrow and leaving in the middle. Three of the four re-ran the main bug with the real 10-minute timer to rule out the test flag. I then reproduced it myself on the live tool, on a private copy of the program, and on a private copy of the program as it was before today's work, which is how we know today's changes did not cause it.

The freeze was found by the fourth tester, who walked Track your progress, Reset, the icons and a returning visit. I reproduced it on the private copy and then cut it down in small test programs until one line made the difference (the rule is in the table below).

What the test browser cannot do: it has no sound (nobody heard the chime), it is not a real phone (screen lock and tab discarding were imitated by leaving the page and coming back), and no test crossed midnight (the once-a-day questions and a real next-day return were not seen).

## Bugs fixed in the program, live since December 25

All verified on the private copy unless the last column says otherwise. The freeze, the reloaded round, the AI line and the reset warning were seen again on the live tool after publishing.

<div class="bugs" markdown="1">

| Severity | What happened | Fix | Checked |
|---|---|---|---|
| <span class="sev-high">High</span> | A round whose page was reloaded, or left and reopened, ended on "What are you procrastinating on?". No credit, no time tracked, and retyping the task started it from zero. Found by three testers, reproduced more than 13 times, also with the real timer. | The program records where the person is. When GuidedTrack restarts it from the top, a block before the first page sends the flow to "Time's up. How did it go?". | Reload mid-round; reload again on "Time's up"; back arrow and reload on the result page; two rounds in a row with the tab closed and reopened; a round after using the back arrow. Each ended on "Time's up" and counted once. |
| <span class="sev-high">High</span> | Same bug on the short exercise timers: a reloaded stretch, jumping jacks, energetic breathing or the anxiety breath ended on the first screen. | Same recovery: the flow goes to the page after that exercise. | With the real 60-second stretch and 10-second breath: the next exercise, then the boosts page, then the step page. |
| <span class="sev-high">High</span> | **From today's Track your progress screen.** The tab froze on "Back to Unstuck", or on Reset's "No, keep everything", once the tracker had been opened and the page then reloaded (also without a reload: clock, back, clock, back arrow, clock, back). Clicking the clock or the round arrow while the tracker was open was a third way in. | GuidedTrack's rule, found by cutting the case down: after a reload, a menu item must run nothing that can start a page between the answer that closes it and its end. The tracker closed through a loop. It is rebuilt so that every closing answer is the last thing that runs, and the icons hide while a menu screen is open. | The tester's three sequences, plus a reload on every tracker screen (tracker, goal choices, number box, error question) and around a full round. No freeze; time and goal intact. |
| <span class="sev-med">Medium</span> | After "Yes, reset everything" the task question had a back arrow. It led back to "Reset everything?" and then to "What's keeping you stuck right now?" with an empty task, and the flow went on like that. | No back arrow on the page that follows Reset. | No arrow after "Yes" and after "No". |
| <span class="sev-med">Medium</span> | A tracker visit put a back arrow on pages that have none ("Time's up", the result page, once the running timer). On the result page it returned to "Time's up", which could be answered again. Later the arrow also walked back into the tracker. | No back arrow on the page a person returns to from the tracker. | "Time's up", the result page and the timer page had no arrow after a tracker visit; on later pages the arrow goes to the previous page of the tool, never into the tracker. |
| <span class="sev-med">Medium</span> | A reloaded exercise timer started again from its full time (a stretch showed 00:50, then 00:56 after the reload). | Each exercise keeps its end time, like the round timer. | Stretch reloaded at 8 seconds showed 00:48. |
| <span class="sev-med">Medium</span> | Anxiety path only: a reload during the round restarted the full 10 minutes, and "Time's up" had a back arrow that started a whole new round with no way out. | The two "start" answers of the anxiety question now jump straight to the timer. | Reload showed the time left; "Time's up" has no back arrow. |
| <span class="sev-med">Medium</span> | After "I've finished the whole task", the calendar event for tomorrow was still named after the finished task. | A finished task is left out: the event reads "Unstuck: ten minutes on the task". | Both calendar links, and the helper's answer for an empty task. |
| <span class="sev-med">Medium</span> | With no saved next step, the last page offered only "Start a new task", which starts the task's time and goal again. A time goal could not outlive one sitting. | The last page offers "Continue this task" for an unfinished task. | Stopped with an empty note, reloaded, continued: the finished step and the time were still there. |
| <span class="sev-med">Medium</span> | When the day's AI suggestions are used up the button disappears and nothing says why. (In normal use the limit is 100 a day per person; testers hit the test limit of 3.) | The step page says: "You've used today's AI suggestions. Describe the step yourself, it works just as well." | On the live tool after publishing (the private copy has no AI service): the line appeared after the third suggestion and the button was gone. |
| <span class="sev-low">Low</span> | "Your owl will be here when you come back." was shown while it was still an egg, which also gives away what hatches. | "Your egg will be here..." until it has hatched. | Seen after one round. |
| <span class="sev-low">Low</span> | Uneven gaps between the three bullets of "Getting unstuck" (they were two lists). | One list. | One list, three bullets. |
| <span class="sev-low">Low</span> | The calendar box and the if-then box had 10px between paragraphs, against your 16px rule. | 16px. | Measured: 16px. |
| <span class="sev-low">Low</span> | The reset warning mentioned "today's owl count", which nothing explains. | "This clears your task, your finished steps, your tracked time and time goal, any saved next step and your owl, along with the owls you grew today. You can't undo it." | Tests, and seen on the live tool. |
| <span class="sev-low">Low</span> | The goal line on Track your progress repeated itself ("60 minutes on this task. 50 to go."). | "Goal: 60 minutes. 50 to go." and "Goal: 60 minutes. Reached." | Tests only. |

</div>

Two things to know about these fixes:

- After a recovered round the result page shows a back arrow where it normally has none. Pressing it stays on the result page, and nothing is counted twice.
- After a visit to the tracker or to Reset, the page the person returns to has no back arrow, and the arrow on later pages stops at that page. While a tracker or Reset screen is open, the clock, bell and round-arrow icons are hidden (the share icon stays).

## The ten findings left open on December 24, and where each stands

### Fixed in pull request 24, live since December 25 (the page, in the team's repository)

<div class="bugs" markdown="1">

| Severity | What happened | Fix made, as seen on the preview and on the live page |
|---|---|---|
| <span class="sev-med">Medium</span> | A long unbroken text, such as a pasted link as the task, ran out of the card, and on a phone the whole page scrolled sideways. | Long words wrap. A 150-character link: page width 390 of 390 on every page. |
| <span class="sev-low">Low</span> | The share box stayed open when the page changed. On a phone it covered the "Time's up" heading and the first two answers. | It closes when an answer is picked and when a timer ends, and stays open while the timer runs. |
| <span class="sev-low">Low</span> | The share box's sentence ended in a colon with no link visible after it, and "Copy link" copied the whole sentence instead of the link. | The link is shown under the sentence, and "Copy link" copies the link alone. |
| <span class="sev-low">Low</span> | Checkboxes sat on the left border of their row with about 50px of empty space before the label, so at phone width the options wrapped to four or five lines. | The box sits inside the row and the label uses the row's width. |
| <span class="sev-low">Low</span> | On a freshly loaded page the answer under the pointer got a blue outline, and checkbox rows a gray tick, although nothing was selected. | Hover is a gray outline with no tick; blue means chosen. |
| <span class="sev-low">Low</span> | The "Other (please specify)" box on the feeling page had a double border, square corners and a check mark over the text. | It looks like the answers above it, with the check mark at the right, clear of the text. |
| <span class="sev-low">Low</span> | A question's bold text and the gray tip under it sat 4 to 6px apart, against the blank-line rule. | 16px, measured. |
| <span class="sev-low">Low</span> | The calendar file had lines up to 184 bytes; the standard asks for a break at 75. | Lines are folded at 75 bytes without cutting a character. Longest line 75, same content once unfolded. Not tried in Apple Calendar or Outlook. |

</div>

Testing on the preview caught two things my first version of the fixes got wrong, both corrected in the same pull request:

- The hover fix did nothing on the first question ("What's keeping you stuck right now?"), the page where the pointer most often rests on an answer. That page carries a style of its own inside the program, with a blue hover that outranked the page's. The page's stylesheet now outranks it. The program's rule is harmless and can come out at the next program publish.
- The tip sat 10px under its question, not 16. I had added the question's 6px to the tip's 10px, but two margins that touch do not add up: the larger one wins. The 16px now sits on the tip alone, and the test models it that way.

One thing noticed and left alone, because it was not among the eight: on questions with checkboxes or an "Other" box, GuidedTrack's "Next" is a full-width rectangle with square corners, unlike the rounded buttons elsewhere.

### Fixed and live since December 25 (suggestion server and program)

<div class="bugs" markdown="1">

| Severity | What happened | Fix made |
|---|---|---|
| <span class="sev-med">Medium</span> | Asking for another AI suggestion often returned a rewording of an earlier one. | The program sends the suggestions already shown for the step (the five most recent), and the model is told to suggest a clearly different action. The list starts again with a new step, a new task and Reset. Seen live: three different actions in a row. |
| <span class="sev-med">Medium</span> | The Reminders menu item (the bell, hidden while reminder emails are off) was built the way the tracker was, so it would have frozen the tab the same way after a reload. | Rebuilt like the tracker. One wording change came with it: on the two "couldn't do it right now" screens the button "OK" became "Back to Unstuck". |

</div>

### Dropped, as you decided

- For a specific task the AI's "tiny step" was sometimes the whole task. The prompt was left as it is.

### GuidedTrack behaviour, no clean fix found

<div class="bugs" markdown="1">

| Severity | What happens | Note |
|---|---|---|
| <span class="sev-low">Low</span> | On the tracker and Reset screens, an answer picked on an earlier visit ("Back to Unstuck", "Try another number") still shows its blue tick. | GuidedTrack remembers the last answer of a page it shows again. |
| <span class="sev-low">Low</span> | Text typed into a box but not yet submitted was lost after a visit to the tracker and back (seen once). | The page is drawn again on return. |
| <span class="sev-low">Low</span> | Reloading "Time's up" logs a browser error: the chime may not play without a click first. No visible effect. The likely consequence, which nobody could hear: **after a reload or a return during a round, the chime at the end is silent.** | Browser rule, cannot be overridden. It matters for suggestion 1 below. |
| <span class="sev-low">Low</span> | "Next" on the feeling page with nothing chosen, and "Start" with only spaces typed, look active and do nothing, with no hint. | GuidedTrack's own validation. |
| <span class="sev-low">Low</span> | The back arrow from "Ready to start?" sometimes returns to an empty step box (seen twice, not reproducible on demand). | The typed step is cleared once saved. |
| <span class="sev-low">Low</span> | The boosts page and the exercise pages have no back arrow, so a mistaken "Next" cannot be undone there. | Side effect of keeping the arrow away from timers. |

</div>

### Before reminder emails are switched on

The menu item is ready. What is left is yours: the two settings that switch the emails on (`RESEND_API_KEY` and `REMIND_FROM` on the suggestion server). After that, one real sign-up should be walked through on the live page, because those screens could only be tested with stand-ins.

### Seen once

- A round on the anxiety path ended after about 5 seconds instead of 20 (phone width). Most likely the anxiety restart bug fixed above.
- While checking the fix, one run that closed the tab 3 seconds after starting the round came back to the step page instead of "Time's up", with the task and its time intact. The same sequence repeated three times gave "Time's up". Most likely the tab closed before GuidedTrack had saved the round's start.

### Working as you decided earlier

- No way to end a round early. Three testers asked for one independently (see suggestion 6).
- The share icon stays visible during countdowns.

## What held up

- Rounds, time and the owl were never counted twice: not after a reload, the back arrow or three fast clicks on an answer.
- The owl grew correctly through seven rounds on one task and through a hatch across four tasks; time on the task went 10 to 80 minutes in step.
- A task with `& % ; " < > # ,` and "café" was shown as plain text everywhere and survived in both calendar links.
- Both calendar links: right title, tomorrow at the chosen time, 10 minutes long, link back to the tool.
- Nothing overflowed at phone width except the checkbox rows and the long-link case above.
- "Not sure" leads to the matching technique for all six options.
- Track your progress showed the right time after every round (0, 10, 20, 30 minutes), listed the finished steps oldest first, and added nothing for "I got stuck" or "I didn't get started".
- Time goals: the three presets and typed goals of 10, 15, 45, 90 and 6000 minutes were accepted; 0, 5, 9, 6001 and -30 were refused with a clear message. A new task starts at 0 minutes with no goal.
- Reset: "No" changes nothing, "Yes" lands on the task question and the tracker then says there is nothing to track.
- A reload, and closing and reopening the browser, kept the task, its time, the steps and the goal.

## What can be made clearer

The testers wrote down every place where the text left them guessing. Merged and ranked, these are the changes I would make, best first. Where I propose wording it follows the Clearer Thinking copy rules (literal, short, no promise the tool cannot keep). Nothing below has been changed in the tool.

### 1. Say how you will know the 10 minutes are over

On "Ready to start?" the tip reads: "A 10-minute timer will start. Leave this tab open, go do it, and come back when the time is up." A chime plays at the end, and no page mentions it. All three testers who ran rounds asked how they would know.

<div class="copy" markdown="1">

Proposed: "A 10-minute timer will start. Keep this tab open with the sound on: a chime plays when the time is up."

</div>

**For:** the person is meant to be away from the screen, so this is the one fact the page has to give. **Against:** the chime is silent when the phone is muted, and very likely when the tab was reloaded during the round (see the open bug above), so the line promises something that sometimes fails. Worth one check by ear on a phone before shipping.

**Score: 9/10.**

### 2. Add "I made progress, but I'm not finished" to "Time's up"

The five answers are finished the step, finished the whole task, got stuck, didn't get started, pick a different step. None fits the most likely outcome of ten minutes: worked the whole time, step not done. Today that person has to pick a false answer, and three of the false ones add no time, which undermines the new time tracking.

The new answer would count the round (10 minutes, the owl grows) and keep the same step in the box for the next round.

**For:** flagged by all three testers; it makes "time on this task" honest. **Against:** six answers on one page, and you would have to decide whether an unfinished step appears under "Steps you've finished".

**Score: 8/10.**

### 3. Make "Right now" say what it does

After the first round the tool asks "When will you use Unstuck next?" with "Tomorrow, at a time I pick", "Next time I notice I'm avoiding something" and "Right now". All three testers read the question as the end of the session; the way to keep working is the third option, which does not say so.

<div class="copy" markdown="1">

Proposed: rename the option "Right now: another 10 minutes".

</div>

**For:** one label, no change to the flow. **Against:** the bigger fix some testers wanted, asking this only when the person stops, would lose everyone who closes the tab without pressing "I'm stopping", and the planning question is the part with a study behind it. So rename only.

**Score: 8/10.**

### 4. Tell people their progress is saved, and where

The last page says: "Your owl will be here when you come back. Close this tab whenever you like." It does not say that the task, its time and the goal are kept, or that they live in this browser.

<div class="copy" markdown="1">

Proposed: "Your task, your time and your owl are saved in this browser. Come back to this page to pick them up."

</div>

**For:** with time tracking and a goal, "will it be here tomorrow" is now a real question. **Against:** it holds only while the browser keeps the site's data (a private window or cleared cookies lose it), and no test crossed a night, so the sentence should be checked with one real next-day visit first.

**Score: 7/10.**

### 5. Back "Research-backed" with sources

The subtitle on the first page says "Research-backed techniques to help you overcome procrastination". One page names a study (Gollwitzer and Sheeran, 2006). The testers listed claims that carry none: energetic breathing, pink or white noise, temptation bundling, "Procrastination affects a huge number of people", "Many people find that explaining it is enough to get unstuck", "Getting stuck on the same task more than once is common".

The change: one "Why this works" line with a link on each technique page, and any claim without a good source reworded as a suggestion.

**For:** the Clearer Thinking writing rule asks for a link on every non-obvious empirical claim, and the skeptical part of the audience checks exactly this. **Against:** it needs a real literature check per claim, with the papers read, and it adds text to pages meant to be quick. I have not looked the sources up, so none are proposed here.

**Score: 7/10.**

### 6. Tell people what to do when they finish early

The timer page says: "Go do it. A few options will appear here once the timer is over." There is no way to end the round, which is your earlier decision. All three testers asked for one, because a tiny step can take two minutes.

<div class="copy" markdown="1">

Proposed, keeping your rule: add "Finished early? Use the rest of the 10 minutes on the next small step."

</div>

**For:** it answers the question on the page where it comes up, without adding an exit. **Against:** someone who really is done still waits, or reloads. A real "End this round now" link would serve them better; I would score that link 5, because it changes the technique from ten minutes of work into a to-do list, and that is your call.

**Score: 7/10.**

### 7. Explain the dots under the egg

The card shows "● ○ ○ ○ ○ ○ ○" before any round and two filled dots after the first, so the dots read as rounds and are always one ahead. The caption "Finish two rounds and see what hatches" uses "rounds" before the word has been explained.

The change: no dot filled before the first round, and "Finish two 10-minute rounds and see what hatches".

**For:** the card is on almost every page, and three testers misread it. **Against:** cosmetic, and the first dot has meant "the egg" since the owl was built, so the growth stages need renumbering in the owl subprogram.

**Score: 7/10.**

### 8. Tiredness: say when the timer starts, and give the health warning its own line

"Which quick resets will you do?" has one gray tip: "Pick as many as you like, or none. Each has its own short timer, and the next starts right after. Skip the energetic breathing if you're pregnant or have a heart or lung condition, epilepsy, or panic attacks." The first timer starts the moment "Next" is pressed, which nothing says, and the warning is the third sentence of the tip. On the exercise pages the button under the running timer says "Next" although it skips the exercise.

<div class="copy" markdown="1">

Proposed tip: "Tick the ones you'll do now. The first timer starts when you press Next."

Proposed, as its own paragraph above the options: "Skip the energetic breathing if you're pregnant or have a heart or lung condition, epilepsy, or panic attacks."

Exercise pages: rename the button "Skip".

</div>

**For:** safety text should not be the easiest sentence to miss. **Against:** a longer page for a technique that is about getting moving.

**Score: 7/10.**

### 9. Track your progress: say what counts, and in which unit

Six small things on the new screen left the tester guessing.

- "Each finished round adds 10 minutes." A round answered "I got stuck" or "I didn't get started" adds nothing, so "finished round" means a round where the step was finished.
- "Goal: 60 minutes. 50 to go." has no unit on the second number.
- The tip under "Your time goal" says a goal is optional and does not say what it does.
- A goal below the time already worked is accepted and reads "30 of 10 minutes".
- A goal that is not a multiple of 10 is accepted, although time moves in steps of 10 (a goal of 45 goes from "5 minutes to go" to 50 of 45).
- "Back to Unstuck" is said from inside Unstuck.

<div class="copy" markdown="1">

Proposed card note: "Time on this task so far. Each round where you finish your step adds 10 minutes."

Proposed goal line: "Goal: 60 minutes. 50 minutes to go."

Proposed tip: "It's optional. Choose a total for this task, and this screen shows how much is left after each round."

Proposed answer to a goal below the time done: "You've already done 30 minutes on this task. Choose a goal above that."

Proposed button: "Back to my task"

</div>

**For:** the screen is new today, so these are cheap to settle before testers see it, and each is one line. **Against:** the card note changes again if suggestion 2 is adopted (a round with progress would count too), so decide that one first. Rounding typed goals to the nearest 10 is the simpler rule, but it changes a number the person typed.

**Score: 7/10.**

### 10. Give optional boxes a visible way to skip

"Before you go: what's the very next step on this task?" and "Where are you stuck?" are optional, and the only button under an empty box says "Submit". Two testers hesitated.

The change: show "Skip" on the button while the box is empty, with the same page-level styling that already turns "Submit" into "Start" on the first page.

**For:** small, and it removes a moment of doubt at the point where people are leaving. **Against:** the label is drawn by the page's styling, so a screen reader still hears "Submit".

**Score: 6/10.**

### 11. Say what the checklists are for

"A few quick boosts." and "What will you do before you start?" both say: "Do as many of these as you think will help you, then continue." It is unclear whether to do them now or only tick them, and the ticks are used nowhere afterwards.

<div class="copy" markdown="1">

Proposed: "Do any of these now, then press Next. Ticking is optional."

For the phone line on the focus page: "If this page is on your phone, keep it open with the sound on."

</div>

**For:** literal and short. **Against:** saying that ticks are optional invites the question of why the boxes exist. The alternative is to show the ticked items again on "Ready to start?", which is more work.

**Score: 6/10.**

### 12. "What time tomorrow?": say what the time is for

The tip reads: "Ten minutes is enough. Pick a moment you're usually free." It does not say that the time becomes a calendar event the person adds themselves, or that Unstuck sends nothing. The picker opens on the current minute (for example 04:27 PM).

<div class="copy" markdown="1">

Proposed: "Pick a time. On the next screen you can add a 10-minute event to your calendar. Unstuck doesn't send reminders itself."

</div>

**For:** three testers were unsure what they were setting. **Against:** the last sentence turns false the day the email reminders are switched on, and I do not know whether GuidedTrack's time picker can open on a round time.

**Score: 6/10.**

### 13. Anxiety path: four spots

All four come from the tester who walked this path, and tone matters most here.

- "Is what's worrying you a fact, or your reading of the situation?" has no example of either.
- After "It's a fact", the tip still suggests saying "I'm having the thought that...", which treats the fact as a thought.
- "Okay, I'm ready" starts a breathing countdown without saying so, and the breathing page does not say it moves on by itself.
- "No, I'm going to keep avoiding it" reads as a judgment. A neutral label would be "Not right now".

**For:** this is the path for people who arrive stressed, where a wrong note costs most. **Against:** "keep avoiding" may be deliberate, since naming the avoidance is part of the technique. I do not know where that label came from, so check before changing it.

**Score: 6/10.**

### 14. AI suggestions: offer another one, and say where the text goes

To see a second suggestion a person has to press "I'll write my own" and then the AI button again, with no count of what is left. Nothing says before the click that the task text is sent to an AI model (the page after it does).

The change: a third answer "Show another suggestion", and one line under the button: "Sends your task description to an AI model."

**For:** the tester survey already tells participants this, and the tool should say it too. **Against:** an easier "another one" means more AI calls, and it only pays off once repeated suggestions stop being rewordings (open bug above).

**Score: 6/10.**

### 15. "Start a different task" should say the current one is closed

Since today a task carries its time and an optional goal. "Start a different task" drops both without a word.

<div class="copy" markdown="1">

Proposed: "Start a different task (this one's time starts over)".

</div>

**For:** it prevents losing a time goal by accident. **Against:** a long label for a rare regret; "Continue this task" on the last page (fixed above) already covers the common case.

**Score: 5/10.**

## Smaller wording notes

Too small to score one by one; each is a one-line change if you want it.

<div class="notes" markdown="1">

| Where | Note |
|---|---|
| Result page | "🔔 Nice work." The bell reads as a reminder or an alarm. A check mark would not. |
| Step page, first round | "What's one tiny step you could take right now..." never mentions 10 minutes; later rounds ask "What's the next easy thing you can do in 10 minutes?". Use the second form from the start. |
| After "I didn't get started" | "Try an even smaller step this time." sits above a box filled with the same step, and the AI button is greyed out with "Clear the box to ask the AI". Leave the box empty or add "Edit your step to make it smaller." |
| After "I didn't get started" | It never offers to rethink the cause. A link "Or pick a different reason you're stuck" would. |
| "Pick a smaller step" and "Pick a different step" | Both open an empty box; the previous step is gone, so a small edit means retyping. |
| "Saved. Next time, start here" | The first option is "Use that step now", right after the person chose to stop. Put "That's all for today" first. |
| Fully grown owl | "Your next round starts a new egg, or hatch one now." and "Hatch a new owl" do the same thing, and "Hatch" gives an egg. Drop the option or call it "Start a new egg now". |
| Step page after six rounds, phone | "Completed so far" pushes the question about 1,070px down. Show the last three steps. |
| Time line after a round | "Time on this task: 10 minutes." does not say that time is 10 minutes per finished round. Add "(10 per finished round)". |
| "Not sure" page | "fast breathing" here, "Energetic breathing" on the page itself; "check whether it's a fact" is hard to parse. |
| "Don't know where to start" | The button "Okay, I'm ready" does not say ready for what. "Next: write my first step" does. |
| Low motivation | "small time investment" gives no size, "That pull" has no clear referent, and the 1 to 10 rating is never mentioned again. |
| After "Not really" (tiredness) | "Rest first: that's all for today" says two things. "Stop for today and rest" says one. "Try a very small step" opens the usual step page with no word about making it smaller. |
| Headings | "A few quick boosts." ends with a period; the other headings do not. |
| "Getting unstuck" | "Where are you stuck?" does not say the text is shown on the next screen and sent with an AI request. |
| Goal choices | "1 hour" and "2 hours" are then shown as 60 and 120 minutes. Either label them "1 hour (60 minutes)" or show hours on the tracker. |
| Goal number box | 12.5 becomes 13 without a word, and the message "Your answer should be a number." disappears after 2 seconds. |
| Finished task | The page after "I've finished the whole task" does not mention the goal, while the tracker still offers "Change my goal" for a finished task. |
| Tracker before a new task is typed | After "Start a new task" the tracker still shows the finished task until the new one is entered. |

</div>
