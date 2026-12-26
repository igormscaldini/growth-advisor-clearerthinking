"""What the Unstuck review spreadsheet says: every screen of the tool with its wording and where each
choice leads, the flow map, the owl stages and what is new. Pure data and small pure helpers;
review_sheet.py turns it into the Google Sheet.

The wording is copied from the program (guidedtrack/Unstuck.gt, guidedtrack/Unstuck - owl.gt) and
the page (unstuck/assets/host/). tests/test_unstuck_review_sheet.py fails when a quoted line here
is no longer in those files, so the sheet cannot drift from the tool unnoticed.
"""

TOOL_URL = "https://programs.clearerthinking.org/unstuck/"
FAST_URL = TOOL_URL + "?fast=1"

# How the program's own placeholders read in the sheet.
PLACEHOLDERS = {
    "{taskName}": "[your task]", "{action}": "[your step]", "{fearFeeling}": "[the feeling you picked]",
    "{nextNote}": "[the step you saved]", "{aiSuggestion}": "[the suggestion]", "{remindEmail}": "[your email]",
    "{taskMinutes}": "20", "{goalMinutes}": "60", "{goalLeft}": "40", "{roundOfTask}": "2", "{owlWord}": "owl",
    "{planWhenText}": "[the day and time you picked]",
}


def shown(text):
    """A program line as the sheet shows it: placeholders replaced by a readable stand-in."""
    for key, value in PLACEHOLDERS.items():
        text = text.replace(key, value)
    return text


class Screen:
    """One screen. quotes = exact lines of the program or the page shown on it (checked by the tests);
    says = how the sheet describes the screen (may add plain words around the quotes);
    choices = [(what the person presses, where it leads: a screen id or a plain sentence)]."""

    def __init__(self, id, part, title, says, choices=(), when="", quotes=()):
        self.id, self.part, self.title, self.says = id, part, title, says
        self.choices, self.when, self.quotes = list(choices), when, list(quotes)


S = Screen
OWL_CARD = "The owl card sits on top: the drawing, a line about its growth, an encouraging sentence and seven progress dots."

SCREENS = [
    S("1", "Start", "What are you procrastinating on?",
      "Under the title \"Unstuck\" and the line \"Research-backed techniques to help you overcome procrastination, 10 minutes at a time\".\n\n"
      "A text box. Tip: \"Briefly explain the task. If you're not sure, something general is enough: a work task, a chore or errand, a hard conversation, something creative, studying, admin or paperwork.\"",
      [("Start", "2")],
      "First screen, and whenever a new task is started.",
      ["What are you procrastinating on?", "Research-backed techniques to help you overcome procrastination, 10 minutes at a time",
       "Briefly explain the task. If you're not sure, something general is enough: a work task, a chore or errand, a hard conversation, something creative, studying, admin or paperwork."]),
    S("2", "Cause", "What's keeping you stuck right now?",
      "Six cards with an icon each. Above them: \"Task: {taskName}\".",
      [("Anxiety", "3A.1"), ("Low motivation", "3B.1"), ("Tiredness", "3C.1"), ("Difficulty focusing", "3D.1"),
       ("Don't know where to start", "3E.1"), ("Not sure", "3F.1")],
      "After the task. Asked once per task: later rounds on the same task go straight to the step (4).",
      ["What's keeping you stuck right now?", "Task: {taskName}"]),

    # ---- Anxiety
    S("3A.1", "Technique: Anxiety", "Anxiety or fear: a quick technique (1 of 4)",
      "\"Briefly describe what you're feeling right now, and notice where in your body you feel it.\"\n\n"
      "Tip: \"Pick the closest one and press Next, or write your own. Where you feel it is just for noticing; no need to write it down.\"\n\n"
      "Options: Fear of failing · Fear of being judged · Fear of not being good enough · Fear of making a mistake · Fear of bad news · Anxious about the outcome · Sad or heavy-hearted · or your own words.",
      [("Any option, then Next", "3A.2")], "",
      ["Anxiety or fear: a quick technique", "Briefly describe what you're feeling right now, and notice where in your body you feel it.",
       "Pick the closest one and press Next, or write your own. Where you feel it is just for noticing; no need to write it down.",
       "Fear of failing", "Fear of being judged", "Fear of not being good enough", "Fear of making a mistake", "Fear of bad news",
       "Anxious about the outcome", "Sad or heavy-hearted"]),
    S("3A.2", "Technique: Anxiety", "Is what's worrying you a fact, or your reading of the situation?",
      "\"Your feeling: {fearFeeling}\"\n\n\"Whatever it is, it's okay to feel it. No need to push it away or judge it right now.\"",
      [("It's a fact", "3A.3"), ("It's my reading of it", "3A.3"), ("Not sure", "3A.3")], "",
      ["Is what's worrying you a fact, or your reading of the situation?", "Your feeling: {fearFeeling}",
       "Whatever it is, it's okay to feel it. No need to push it away or judge it right now.", "It's a fact", "It's my reading of it"]),
    S("3A.3", "Technique: Anxiety", "A reply to that answer",
      "It's a fact: \"Then it makes sense to feel this way. Some things really are hard, and some outcomes really can go badly. One small step is still possible. Doing something usually tells you more than avoiding it does.\"\n\n"
      "It's my reading of it: \"Then you can notice it as a reading, not a certainty. You don't need to settle it before you start.\"\n\n"
      "Not sure: \"That's okay. You don't have to settle it now. One small step works either way.\"\n\n"
      "Tip under each: \"If the thought comes back, try saying to yourself: \"I'm having the thought that...\" It's a thought, not an order, and you can start anyway.\"",
      [("Okay, I'm ready", "3A.4")], "",
      ["Then it makes sense to feel this way. Some things really are hard, and some outcomes really can go badly. One small step is still possible. Doing something usually tells you more than avoiding it does.",
       "Then you can notice it as a reading, not a certainty. You don't need to settle it before you start.",
       "That's okay. You don't have to settle it now. One small step works either way.",
       "If the thought comes back, try saying to yourself: \"I'm having the thought that...\" It's a thought, not an order, and you can start anyway.",
       "Okay, I'm ready"]),
    S("3A.4", "Technique: Anxiety", "Take one deep inhale and one deep exhale.",
      "A 10-second countdown. The page moves on by itself when it ends.",
      [("Next (or wait)", "4")], "",
      ["Take one deep inhale and one deep exhale."]),

    # ---- Low motivation
    S("3B.1", "Technique: Low motivation", "Low motivation: a quick technique (1 of 3)",
      "\"Task: {taskName}\"\n\n\"Take a moment to imagine this task is already done.\"\n\n"
      "\"From 1 to 10, how good would that feel?\" Tip: \"1 means not at all, 10 means wonderful.\" Ten buttons, 1 to 10.",
      [("Any number", "3B.2")], "",
      ["Low motivation: a quick technique", "Take a moment to imagine this task is already done.",
       "From 1 to 10, how good would that feel?", "1 means not at all, 10 means wonderful."]),
    S("3B.2", "Technique: Low motivation", "Is it worth a small time investment to make a little progress right now?", "",
      [("Yes, worth it", "3B.3"), ("Not really sure", "3B.3")], "",
      ["Is it worth a small time investment to make a little progress right now?", "Yes, worth it", "Not really sure"]),
    S("3B.3", "Technique: Low motivation", "A reply to that answer, and two ways to start",
      "Yes, and a rating of 5 or more: \"Good. That pull is worth using, so let's turn it into one small step.\"\n\n"
      "Yes, and a rating under 5: \"Okay. It may not feel great, and that's fine. A small step still moves it forward.\"\n\n"
      "Not really sure: \"That's okay. Even a tiny bit of progress can shift how a task feels, and it's usually worth one small, low-effort step.\"\n\n"
      "Then: \"Two ways to make starting easier:\"\n"
      "• \"Just start: promise yourself only the first few minutes. Once you've started, you'll often keep going.\"\n"
      "• \"Temptation bundling: pair the task with something you enjoy, like a favorite drink or playlist.\"",
      [("Okay, I'm ready", "4")], "",
      ["Good. That pull is worth using, so let's turn it into one small step.",
       "Okay. It may not feel great, and that's fine. A small step still moves it forward.",
       "That's okay. Even a tiny bit of progress can shift how a task feels, and it's usually worth one small, low-effort step.",
       "Two ways to make starting easier:",
       "Just start: promise yourself only the first few minutes. Once you've started, you'll often keep going.",
       "Temptation bundling: pair the task with something you enjoy, like a favorite drink or playlist."]),

    # ---- Tiredness
    S("3C.1", "Technique: Tiredness", "Tiredness: a quick technique. Which quick resets will you do?",
      "Tick boxes: Quick stretch (60 seconds) · Jumping jacks or marching in place (30 seconds) · Energetic breathing, seated (30 seconds).\n\n"
      "Tip: \"Pick as many as you like, or none. Each has its own short timer, and the next starts right after. Skip the energetic breathing if you're pregnant or have a heart or lung condition, epilepsy, or panic attacks.\"",
      [("Next, with any ticked", "3C.2"), ("Next, with none ticked", "3C.3")], "",
      ["Tiredness: a quick technique", "Which quick resets will you do?",
       "Pick as many as you like, or none. Each has its own short timer, and the next starts right after. Skip the energetic breathing if you're pregnant or have a heart or lung condition, epilepsy, or panic attacks.",
       "Quick stretch (60 seconds)", "Jumping jacks or marching in place (30 seconds)", "Energetic breathing, seated (30 seconds)"]),
    S("3C.2", "Technique: Tiredness", "One timer for each reset that was ticked",
      "\"Stretch for 60 seconds, standing or seated.\" Tip: \"Reach up, bend gently to each side, then roll your shoulders. Move slowly and stop if anything hurts.\"\n\n"
      "\"Do jumping jacks for 30 seconds.\" Tip: \"Or march in place if jumping isn't possible right now.\"\n\n"
      "\"Sit down and do energetic breathing for 30 seconds.\" Tip: \"A short, sharp exhale, then a fuller inhale, at a quick, steady pace. It can make you lightheaded, so stay seated, and don't do it while driving or in water (a bath or a pool). If you feel dizzy, stop and breathe normally.\"",
      [("Next (or wait) on the last timer", "3C.3")],
      "One page per ticked reset, in this order. Each moves on by itself when its countdown ends.",
      ["Stretch for 60 seconds, standing or seated.", "Reach up, bend gently to each side, then roll your shoulders. Move slowly and stop if anything hurts.",
       "Do jumping jacks for 30 seconds.", "Or march in place if jumping isn't possible right now.",
       "Sit down and do energetic breathing for 30 seconds.",
       "A short, sharp exhale, then a fuller inhale, at a quick, steady pace. It can make you lightheaded, so stay seated, and don't do it while driving or in water (a bath or a pool). If you feel dizzy, stop and breathe normally."]),
    S("3C.3", "Technique: Tiredness", "A few quick boosts.",
      "Tick boxes: \"Splash some cold water on your face.\" · \"Drink some water, or caffeine if it isn't late in the day.\" · \"Put on some energetic music.\"\n\n"
      "Tip: \"Do as many of these as you think will help you, then continue.\"",
      [("Next, after a reset or a boost", "3C.4"), ("Next, with nothing done at all", "4")], "",
      ["A few quick boosts.", "Do as many of these as you think will help you, then continue.", "Splash some cold water on your face.",
       "Drink some water, or caffeine if it isn't late in the day.", "Put on some energetic music."]),
    S("3C.4", "Technique: Tiredness", "Are you feeling a little better and more ready to take this on?",
      "Tip: \"No worries either way, we'll start small.\"",
      [("Yeah, a bit better", "4"), ("Not really", "3C.5")],
      "Only when at least one reset or boost was done.",
      ["Are you feeling a little better and more ready to take this on?", "No worries either way, we'll start small.", "Yeah, a bit better", "Not really"]),
    S("3C.5", "Technique: Tiredness", "That's okay. When you're this tired, make the step even smaller than usual, or give yourself permission to rest first.", "",
      [("Try a very small step", "4"), ("Rest first: that's all for today", "11")], "After \"Not really\".",
      ["That's okay. When you're this tired, make the step even smaller than usual, or give yourself permission to rest first.",
       "Try a very small step", "Rest first: that's all for today"]),

    # ---- Difficulty focusing
    S("3D.1", "Technique: Difficulty focusing", "Difficulty focusing: a quick technique. What will you do before you start?",
      "\"Set yourself up to succeed: clear away anything that pulls at your attention before you start.\"\n\n"
      "Tick boxes:\n"
      "• \"Silence your phone and put it face down. If this page is on your phone, keep it open for the timer.\"\n"
      "• \"Close extra tabs and silence notifications.\"\n"
      "• \"Tell people you'll be busy for a few minutes.\"\n"
      "• \"Pick a sound that helps you with this kind of task: music without lyrics, pink or white noise, or quiet. What works differs from person to person, so experiment.\"\n"
      "• \"Try temptation bundling: pair the task with a small treat you only allow yourself while working on it, like a favorite drink or snack.\"\n\n"
      "Tip: \"Do as many of these as you think will help you, then continue.\"",
      [("Next", "4")], "",
      ["Difficulty focusing: a quick technique", "What will you do before you start?",
       "Set yourself up to succeed: clear away anything that pulls at your attention before you start.",
       "Silence your phone and put it face down. If this page is on your phone, keep it open for the timer.",
       "Close extra tabs and silence notifications.", "Tell people you'll be busy for a few minutes.",
       "Pick a sound that helps you with this kind of task: music without lyrics, pink or white noise, or quiet. What works differs from person to person, so experiment.",
       "Try temptation bundling: pair the task with a small treat you only allow yourself while working on it, like a favorite drink or snack."]),

    # ---- Don't know where to start
    S("3E.1", "Technique: Don't know where to start", "Don't know where to start: a quick technique",
      "\"Task: {taskName}\"\n\n"
      "\"A vague task gets clearer once the first step is concrete. Picture the very first physical action, like opening the file or writing one sentence.\"\n\n"
      "\"Still unsure? Ask someone who has done this kind of task, or use Suggest with AI on the next screen and judge its ideas yourself.\"",
      [("Okay, I'm ready", "4")], "",
      ["Don't know where to start: a quick technique",
       "A vague task gets clearer once the first step is concrete. Picture the very first physical action, like opening the file or writing one sentence.",
       "Still unsure? Ask someone who has done this kind of task, or use Suggest with AI on the next screen and judge its ideas yourself."]),

    # ---- Not sure
    S("3F.1", "Technique: Not sure", "Which of these do you think would help most now?",
      "Tip: \"Go with your first guess.\"",
      [("Anxiety: name the feeling, check whether it's a fact, then breathe.", "3A.1"),
       ("Low motivation: picture the task done and decide whether a little progress is worth it.", "3B.1"),
       ("Tiredness: a quick stretch, jumping jacks or fast breathing.", "3C.1"),
       ("Difficulty focusing: clear away distractions before you start.", "3D.1"),
       ("Don't know where to start: name the smallest first step, with AI ideas if you want.", "3E.1"),
       ("None of these, go straight to a tiny step.", "4")], "",
      ["Which of these do you think would help most now?", "Go with your first guess.",
       "Anxiety: name the feeling, check whether it's a fact, then breathe.",
       "Low motivation: picture the task done and decide whether a little progress is worth it.",
       "Tiredness: a quick stretch, jumping jacks or fast breathing.", "Difficulty focusing: clear away distractions before you start.",
       "Don't know where to start: name the smallest first step, with AI ideas if you want.", "None of these, go straight to a tiny step."]),

    # ---- The step
    S("4", "The step", "What's one tiny step you could take right now that's on the path toward getting this done?",
      OWL_CARD + "\n\n\"Task: {taskName}\", then the steps finished so far under \"Completed so far\" (from the second round).\n\n"
      "A text box. Tip: \"Keep it small. It just needs to move things forward a little.\" Example in the box: \"e.g. Open the doc and write a rough outline...\"\n\n"
      "From the second round on the question is: \"What's the next easy thing you can do in 10 minutes?\"\n\n"
      "Under the box: the button \"✨ Suggest with AI\" (dimmed while the box holds text).",
      [("Next", "5 (5a on the anxiety path, on the first round of a task)"), ("✨ Suggest with AI", "4a")],
      "Every round. After \"I didn't get started\" it adds \"No problem. Try an even smaller step this time.\" and keeps the same step in the box; after \"I got stuck\" it adds \"You said you're stuck on: ...\".",
      ["What's one tiny step you could take right now that's on the path toward getting this done?",
       "What's the next easy thing you can do in 10 minutes?", "Keep it small. It just needs to move things forward a little.",
       "e.g. Open the doc and write a rough outline...", "✨ Suggest with AI", "Completed so far",
       "No problem. Try an even smaller step this time.", "You said you're stuck on: "]),
    S("4a", "The step", "Suggest with AI",
      "One suggestion: \"✨ {aiSuggestion}\"\n\n"
      "Tip: \"This suggestion comes from an AI model. You can edit it on the next screen. If your task description was broad, this is a best guess.\"\n\n"
      "Asked again for the same step, it gives a different idea. When it can't answer: \"Couldn't get a suggestion right now. Try again, or just describe it yourself.\" "
      "After 100 suggestions in a day: \"You've used today's AI suggestions. Describe the step yourself, it works just as well.\"",
      [("Use this step", "4, with the suggestion in the box to edit"), ("I'll write my own", "4")],
      "Only when \"Suggest with AI\" is pressed.",
      ["Suggest with AI", "This suggestion comes from an AI model. You can edit it on the next screen. If your task description was broad, this is a best guess.",
       "Use this step", "I'll write my own", "Couldn't get a suggestion right now. Try again, or just describe it yourself.",
       "You've used today's AI suggestions. Describe the step yourself, it works just as well."]),

    # ---- Start the round
    S("5", "Start the round", "Ready to start?",
      OWL_CARD + "\n\n\"Task: {taskName}\"\n\n\"Next 10 minutes: {action}\"\n\n"
      "Tip: \"A 10-minute timer will start. Leave this tab open, go do it, and come back when the time is up. Ten minutes is enough for one tiny step.\"",
      [("Yes, let's go", "6"), ("Pick a different step", "4")],
      "Every round, except the first round of a task reached through Anxiety (5a).",
      ["Ready to start?", "Next 10 minutes: {action}",
       "A 10-minute timer will start. Leave this tab open, go do it, and come back when the time is up. Ten minutes is enough for one tiny step.",
       "Yes, let's go", "Pick a different step"]),
    S("5a", "Start the round", "You can start on the task even though it makes you anxious. Will you work on this task now?",
      "Same screen as 5, with this question instead.\n\n"
      "Tip: \"If yes, a 10-minute timer will start. Leave this tab open, go do it, and come back when the time is up. Ten minutes is enough for one tiny step.\"",
      [("Yes, start the 10-minute timer", "6"), ("No, I'm going to keep avoiding it", "5b")],
      "Anxiety only, first round of a task.",
      ["You can start on the task even though it makes you anxious. Will you work on this task now?",
       "If yes, a 10-minute timer will start. Leave this tab open, go do it, and come back when the time is up. Ten minutes is enough for one tiny step.",
       "Yes, start the 10-minute timer", "No, I'm going to keep avoiding it"]),
    S("5b", "Start the round", "What would you like to do?",
      "\"Fair enough, and no judgment. Avoiding it is a choice too, and you can come back any time. If this step feels too big, pick a smaller one. The timer's here whenever you're ready.\"",
      [("Start the 10-minute timer", "6"), ("Pick a smaller step", "4"), ("That's all for today", "11")],
      "After \"No, I'm going to keep avoiding it\".",
      ["Fair enough, and no judgment. Avoiding it is a choice too, and you can come back any time. If this step feels too big, pick a smaller one. The timer's here whenever you're ready.",
       "What would you like to do?", "Start the 10-minute timer", "Pick a smaller step", "That's all for today"]),

    # ---- The round
    S("6", "The round", "Go do it. A few options will appear here once the timer is over.",
      OWL_CARD + " The encouraging sentence changes every round.\n\n\"Working on: {taskName}\"\n\n\"This round: {action}\"\n\n"
      "A 10:00 countdown and no buttons: the page moves on by itself.",
      [("(the timer ends)", "7")],
      "If the page is reloaded, it counts down what is left and still ends on 7.",
      ["Go do it. A few options will appear here once the timer is over.", "Working on: {taskName}", "This round: {action}"]),
    S("7", "The round", "Time's up. How did it go?",
      "A chime plays.\n\n\"Task: {taskName}\"\n\n\"This round: {action}\"",
      [("I've finished this step", "8"), ("I've finished the whole task", "8, and the task is marked as done"),
       ("I got stuck", "7a (the round doesn't count)"),
       ("I didn't get started", "4, with the same step kept in the box (the round doesn't count)"),
       ("Pick a different step", "4 (the round doesn't count)")], "",
      ["Time's up. How did it go?", "I've finished this step", "I've finished the whole task", "I got stuck", "I didn't get started", "Pick a different step"]),
    S("7a", "The round", "Getting unstuck. Where are you stuck?",
      "\"Try one of these:\"\n"
      "• \"Explain it: describe what has you stuck below, as if to someone who knows nothing about the task. Many people find that explaining it is enough to get unstuck.\"\n"
      "• \"Brainstorm: list ideas for 3 minutes without judging them, then pick one.\"\n"
      "• \"Ask: talk to someone who has done this kind of task, or use Suggest with AI on the next screen.\"\n\n"
      "From the second time on the same task: \"Getting stuck on the same task more than once is common. If it keeps happening, a coach can help you work out why. Clearer Thinking offers paid coaching:\" with a link, \"see the coaching options\".\n\n"
      "A text box. Tip: \"Optional. Type it out as if to someone who knows nothing about the task.\"",
      [("Next", "4, where the note is shown and is sent to the AI along with the task")],
      "After \"I got stuck\".",
      ["Getting unstuck", "Where are you stuck?", "Try one of these:",
       "Explain it: describe what has you stuck below, as if to someone who knows nothing about the task. Many people find that explaining it is enough to get unstuck.",
       "Brainstorm: list ideas for 3 minutes without judging them, then pick one.",
       "Ask: talk to someone who has done this kind of task, or use Suggest with AI on the next screen.",
       "Getting stuck on the same task more than once is common. If it keeps happening, a coach can help you work out why. Clearer Thinking offers paid coaching:",
       "see the coaching options", "Optional. Type it out as if to someone who knows nothing about the task."]),

    # ---- After the round
    S("8", "After the round", "Round done",
      "The owl card, with the owl one stage further.\n\n"
      "\"🔔 Nice work. You did the hard part. Round {roundOfTask} on this task: done.\" When the whole task is finished: \"🎉 That task is done. Nice work.\"\n\n"
      "Then the time: \"Time on this task: {taskMinutes} minutes.\" After the first round: \"Time on this task: 10 minutes. To set a time goal, open More at the top right and choose Track your progress.\" "
      "With a time goal: \"Time on this task: {taskMinutes} of {goalMinutes} minutes. {goalLeft} to go.\", and \"🎯 Goal reached: ...\" once it is met.",
      [("(same page continues)", "9 on the first finished round of the day, otherwise 10")],
      "After \"I've finished this step\" or \"I've finished the whole task\".",
      ["🔔 Nice work. You did the hard part. Round {roundOfTask} on this task: done.", "🎉 That task is done. Nice work.",
       "Time on this task: {taskMinutes} minutes.",
       "Time on this task: 10 minutes. To set a time goal, open More at the top right and choose Track your progress.",
       "Time on this task: {taskMinutes} of {goalMinutes} minutes. {goalLeft} to go.", "🎯 Goal reached: "]),
    S("9", "After the round", "When will you use Unstuck next?",
      "Tip: \"Deciding now makes coming back more likely: in studies, people who planned when and where they'd act followed through more often than people who only intended to (Gollwitzer and Sheeran, 2006).\"",
      [("Tomorrow, at a time I pick", "9a"), ("Next time I notice I'm avoiding something", "9b"),
       ("Right now", "4 (or 1 when the task is finished)")],
      "Once a day, on the first finished round.",
      ["When will you use Unstuck next?",
       "Deciding now makes coming back more likely: in studies, people who planned when and where they'd act followed through more often than people who only intended to (Gollwitzer and Sheeran, 2006).",
       "Tomorrow, at a time I pick", "Next time I notice I'm avoiding something", "Right now"]),
    S("9a", "After the round", "What time tomorrow?",
      "A time picker. Tip: \"Ten minutes is enough. Pick a moment you're usually free.\"\n\n"
      "Then a box: \"Add it to your calendar so you get a reminder tomorrow.\" with two buttons, \"Google Calendar\" and \"Apple, Outlook or other calendar (downloads a file)\", and the line \"{planWhenText}. The event is ten minutes long and links straight back here.\"",
      [("(the box stays above \"What now?\")", "10")], "After \"Tomorrow, at a time I pick\".",
      ["What time tomorrow?", "Ten minutes is enough. Pick a moment you're usually free.", "Add it to your calendar so you get a reminder tomorrow.",
       "Google Calendar", "Apple, Outlook or other calendar (downloads a file)", "The event is ten minutes long and links straight back here."]),
    S("9b", "After the round", "Your plan for next time",
      "A box: \"Then this is your plan. Say it once, out loud if you can:\"\n\n"
      "\"If I notice I'm avoiding something, then I open Unstuck and do one round.\"\n\n"
      "\"Keep it one click away: save this page to your bookmarks or home screen, or put a note where you work.\" with the link to the tool.",
      [("(the box stays above \"What now?\")", "10")], "After \"Next time I notice I'm avoiding something\".",
      ["Then this is your plan. Say it once, out loud if you can:", "If I notice I'm avoiding something, then I open Unstuck and do one round.",
       "Keep it one click away: save this page to your bookmarks or home screen, or put a note where you work."]),
    S("10", "After the round", "What now?",
      "Under the round's message (8) and, when there is one, the plan box (9a or 9b).",
      [("Another 10 minutes on this task", "4"), ("Start a different task", "1"), ("I'm stopping for now", "10a"),
       ("Start a new task (when the task is finished)", "1"), ("That's all for today (when the task is finished)", "11"),
       ("🥚 Hatch a new owl (only with a full owl)", "10 again with a new egg: \"🥚 A new egg. Your next finished round starts it growing.\" The grown owl joins \"Owls grown today\".")],
      "A task that is not finished shows the first three; a finished task shows \"Start a new task\" and \"That's all for today\".",
      ["What now?", "Another 10 minutes on this task", "Start a different task", "I'm stopping for now", "Start a new task", "That's all for today",
       "🥚 Hatch a new owl", "🥚 A new egg. Your next finished round starts it growing."]),
    S("10a", "After the round", "Before you go: what's the very next step on this task?",
      "A text box. Tip: \"Optional. Write it down while it's fresh, so starting again is easy. It will be waiting here as your next step.\"",
      [("Next, with a step written", "10b"), ("Next, left empty", "11")], "After \"I'm stopping for now\".",
      ["Before you go: what's the very next step on this task?",
       "Optional. Write it down while it's fresh, so starting again is easy. It will be waiting here as your next step."]),
    S("10b", "After the round", "Saved. Next time, start here: {nextNote}", "",
      [("Use that step now", "4, with the step in the box"), ("Start a different task", "1"), ("That's all for today", "11")],
      "After a next step was written.",
      ["Saved. Next time, start here: {nextNote}", "Use that step now"]),

    # ---- Ending
    S("11", "Ending", "That's all for today. Nice work showing up.",
      OWL_CARD + "\n\nWith a saved step: \"Next time, start here: {nextNote}\"\n\n"
      "\"Your {owlWord} will be here when you come back. Close this tab whenever you like.\" (it says \"egg\" before the owl has hatched)\n\n"
      "Then \"When you're back:\" with the choices on the right.",
      [("Start with my saved step (when one was saved)", "4, with the step in the box"),
       ("Continue this task (no saved step, task not finished)", "4"), ("Start a new task", "1")],
      "From 10, 10a, 10b, 5b and 3C.5. A return visit in the same browser reopens the screen the person left, with the owl and the task as they were.",
      ["That's all for today. Nice work showing up.", "Next time, start here: {nextNote}",
       "Your {owlWord} will be here when you come back. Close this tab whenever you like.", "When you're back:",
       "Start with my saved step", "Continue this task", "Start a new task"]),

    # ---- The More menu
    S("M", "More menu", "More (top right of the card)",
      "One button on every screen. It opens a list: Track your progress · Share Unstuck · Get Coaching · Reset everything.\n\n"
      "While a number of minutes is being typed for a time goal, three entries are greyed out, with the note \"Finish this screen to use the greyed-out options.\"",
      [("Track your progress", "M1"), ("Share Unstuck", "M3"), ("Get Coaching", "M4"), ("Reset everything", "M5")],
      "Every screen, timers included: opening it in the middle of a round does not disturb the countdown.",
      ["Track your progress", "Share Unstuck", "Get Coaching", "Reset everything", "Finish this screen to use the greyed-out options."]),
    S("M1", "More menu", "Track your progress",
      "\"Task: {taskName}\"\n\n"
      "A large \"{taskMinutes} minutes\" with the note \"Time on this task so far. Each finished round adds 10 minutes.\" With a goal it reads \"{taskMinutes} of {goalMinutes} minutes\" over a progress bar.\n\n"
      "\"Steps you've finished\", one line per step.\n\n"
      "\"Your time goal\". Without one: \"You haven't set one. It's optional: choose how long you want to work on this task in total.\" With one: \"Goal: {goalMinutes} minutes. {goalLeft} to go.\"\n\n"
      "Before any task: \"Nothing to track yet\" and \"Once you start a task, each round you finish adds 10 minutes here.\"",
      [("Set a time goal / Change my goal", "M1a"), ("Remove my goal", "M1 without a goal"), ("Back to Unstuck", "the screen the person was on")],
      "From the More menu.",
      ["Track your progress", "Time on this task so far. Each finished round adds 10 minutes.", "Steps you've finished", "Your time goal",
       "You haven't set one. It's optional: choose how long you want to work on this task in total.", "Goal: {goalMinutes} minutes. {goalLeft} to go.",
       "Nothing to track yet", "Once you start a task, each round you finish adds 10 minutes here.", "Set a time goal", "Change my goal",
       "Remove my goal", "Back to Unstuck"]),
    S("M1a", "More menu", "How long do you want to work on this task in total?",
      "Tip: \"Time counts in finished rounds of 10 minutes each.\" (plus \"The {taskMinutes} minutes you've already done count too.\" when there are some)\n\n"
      "\"Another amount\" asks \"How many minutes in total?\" with the tip \"Type a number from 10 to 6000. For example, 90 for an hour and a half.\"; anything else gets \"That needs to be a number from 10 to 6000.\"",
      [("30 minutes", "M1"), ("1 hour", "M1"), ("2 hours", "M1"), ("Another amount", "a number, then M1"), ("Never mind", "M1")],
      "From \"Set a time goal\" or \"Change my goal\". The goal belongs to the task: a new task starts without one.",
      ["How long do you want to work on this task in total?", "Time counts in finished rounds of 10 minutes each.", "30 minutes", "1 hour", "2 hours",
       "Another amount", "Never mind", "How many minutes in total?", "Type a number from 10 to 6000. For example, 90 for an hour and a half.",
       "That needs to be a number from 10 to 6000."]),
    S("M2", "More menu", "Reminder emails (built, switched off for now)",
      "Not in the menu yet: it appears once email sending is set up.\n\n"
      "\"Get a reminder email?\" Tip: \"The morning after a day you use Unstuck, we'll email you what you got done and a nudge to do another round. No email on days you don't use it, and you can stop anytime with one click.\"\n\n"
      "\"Yes, set it up\" asks for the email address, with an optional box \"Also send me the Clearer Thinking newsletter\", then: \"Almost done: we sent a link to {remindEmail}.\" Reminders start only after that link is clicked.",
      [("Yes, set it up", "the email form"), ("No thanks", "the screen the person was on")],
      "Switched off.",
      ["Get a reminder email?",
       "The morning after a day you use Unstuck, we'll email you what you got done and a nudge to do another round. No email on days you don't use it, and you can stop anytime with one click.",
       "Yes, set it up", "No thanks", "Also send me the Clearer Thinking newsletter", "Almost done: we sent a link to {remindEmail}."]),
    S("M3", "More menu", "Share Unstuck",
      "A small box with a sentence to share, the tool's address and five buttons: Copy link · X · WhatsApp · LinkedIn · Facebook. On a phone it opens the phone's own share sheet.\n\n"
      "The sentence follows the owl. With an egg: \"I'm using Unstuck to start the things I've been putting off, 10 minutes at a time. Free to try:\" "
      "With a full owl: \"I grew a full owl on Unstuck, one 10-minute round at a time. It helps you start the things you've been putting off. Free to try:\"",
      [("Any button", "shares or copies the link; the tool stays where it was")], "From the More menu.",
      ["Share Unstuck", "Copy link", "WhatsApp", "LinkedIn", "Facebook",
       "I'm using Unstuck to start the things I've been putting off, 10 minutes at a time. Free to try:",
       "I grew a full owl on Unstuck, one 10-minute round at a time. It helps you start the things you've been putting off. Free to try:"]),
    S("M4", "More menu", "Get Coaching",
      "Opens clearerthinking.org/coaching in a new tab. The tool stays open where it was.",
      [("Get Coaching", "the coaching page, in a new tab")], "From the More menu.",
      ["Get Coaching", "https://www.clearerthinking.org/coaching"]),
    S("M5", "More menu", "Reset everything?",
      "Tip: \"This clears your task, your finished steps, your tracked time and time goal, any saved next step and your owl, along with the owls you grew today. You can't undo it.\"",
      [("Yes, reset everything", "1"), ("No, keep everything", "the screen the person was on")], "From the More menu.",
      ["Reset everything?",
       "This clears your task, your finished steps, your tracked time and time goal, any saved next step and your owl, along with the owls you grew today. You can't undo it.",
       "Yes, reset everything", "No, keep everything"]),
]

IDS = [s.id for s in SCREENS]


def targets(where):
    """The screen ids a "where it leads" text names (it starts with them: '4', '8, and ...', '9 on ... otherwise 10')."""
    import re
    return [t for t in re.findall(r"(?<![\w.])(\d+[A-F]?(?:\.\d+)?[ab]?|M\d?a?)(?![\w.])", where) if t in IDS]


def choice_lines(screen):
    return "\n".join(f"{shown(label)}  →  {shown(where)}" for label, where in screen.choices)


# ---- the owl -------------------------------------------------------------------------------------
# (stage, name, caption shown under the drawing, when it shows, what changed on 2026-12-26)
OWL_STAGES = [
    (1, "Egg", "Finish two rounds and see what hatches 🐣", "At the start", "The egg is half its earlier size."),
    (2, "Cracking", "It's starting to crack. One more round and it hatches.", "After 1 finished round", "The egg is half its earlier size."),
    (3, "Hatchling", "It hatched! Keep going and watch it grow.", "After 2 finished rounds", "Eggshells beside the owl, to make it clear that it hatched."),
    (4, "Chick", "Growing fast, keep going.", "After 3 finished rounds", ""),
    (5, "Fledgling", "Getting its feathers now.", "After 4 finished rounds", ""),
    (6, "Young owl", "Almost fully grown.", "After 5 finished rounds", ""),
    (7, "Full owl", "Fully grown. Your next round starts a new egg, or hatch one now.", "After 6 finished rounds", "The owl wears glasses."),
]
OWL_NOTES = [
    "The stage names (Egg, Cracking, ...) are not shown in the tool: the line under the drawing says it.",
    "A round counts when the person answers \"I've finished this step\" or \"I've finished the whole task\" after the timer.",
    "With a full owl, the next finished round starts a new egg that is already cracking, and the grown owl joins \"Owls grown today\", a row of small owls on the card. \"🥚 Hatch a new owl\" does the same at once.",
    "The owl belongs to the person, not to the task: it keeps growing across tasks and days. \"Owls grown today\" starts again each day.",
]

# ---- the first tab -------------------------------------------------------------------------------
WHATS_NEW = [   # (topic, what it is): everything here came after the prototype Spencer and Travis reviewed
    ("Where it lives", "The tool is now a GuidedTrack program at programs.clearerthinking.org/unstuck. The earlier prototype link is retired."),
    ("The More menu", "One button at the top right of the card, on every screen: Track your progress, Share Unstuck, Get Coaching, Reset everything."),
    ("Track your progress", "The time put into the task (10 minutes per finished round), the steps finished, and an optional time goal."),
    ("A sixth cause", "\"Don't know where to start\", next to \"Not sure\"."),
    ("\"I got stuck\"", "A new answer after the timer: three ways to get unstuck, and a link to coaching from the second time on the same task."),
    ("Stopping for now", "The person can write down the next step, and it is waiting on the return visit."),
    ("Planning the next visit", "Once a day, after a finished round: \"When will you use Unstuck next?\", with a calendar reminder or an if-then plan."),
    ("Suggest with AI", "It gives a different idea each time it is asked about the same step."),
    ("Timers", "They keep their place when the page is reloaded."),
    ("Owl drawings", "Smaller eggs, eggshells when it hatches, glasses on the full owl."),
    ("Reminder emails", "An email the morning after a day of use. Built, and switched off for now."),
]

# Where the tool differs from what a reviewer suggested (Spencer's numbered points of 2026-09-04,
# Travis's review of 2026-10-23). Every "quoted" line is the tool's wording and is checked by the tests.
DIFFERENT = [
    ("Spencer, point 1 (the intro text)",
     "There is no intro screen any more. The tool opens on the task question (your point 15), under a one-line description."),
    ("Spencer, point 10 (the milestone question under low motivation)",
     "Dropped. The tiny step is asked once, on its own screen, which also settles Travis's point about being asked twice."),
    ("Spencer, point 12 (fact or interpretation)",
     "The question reads \"Is what's worrying you a fact, or your reading of the situation?\", with a third answer, \"Not sure\"."),
    ("Spencer, points 18 and 19 (tiredness)",
     "Instead of one activity out of four, the person ticks any of three timed resets (stretch, jumping jacks, energetic breathing). "
     "Cold water, water or caffeine and energetic music follow as a checklist with no timer, as Travis suggested."),
    ("Spencer, point 23 (music with no lyrics)",
     "It became a choice, because Travis finds that any music can hurt some tasks: \"Pick a sound that helps you with this kind of task: "
     "music without lyrics, pink or white noise, or quiet. What works differs from person to person, so experiment.\""),
    ("Spencer, point 24 (phone and notifications)",
     "\"Silence your phone and put it face down. If this page is on your phone, keep it open for the timer.\" and "
     "\"Close extra tabs and silence notifications.\""),
    ("Spencer, points 9, 20, 21 and 22 (button placement, skip buttons, timer digits)",
     "These were about the prototype's own buttons and timer. The tool now uses GuidedTrack's buttons, back arrow and countdown."),
]

HOW_TO = [   # (tab or tip, what it is for)
    ("Flow map", "Every path on one page. The numbers are the screen numbers of the \"Every screen\" tab."),
    ("Every screen", "One row per screen, with its wording and where each choice leads. Write your feedback next to it, in the column with your name."),
    ("Owl stages", "The seven drawings and the line under each."),
    ("A quick walk-through", "Open the tool with ?fast=1 at the end of the address (link above): the 10-minute timer lasts 20 seconds and the short exercises 3 to 5 seconds. AI suggestions are limited to 3 a day in that mode."),
]

# ---- the flow map --------------------------------------------------------------------------------
# One entry per box: (row, first column, last column, kind, text). Columns: 1..6 are the six lanes
# (one per cause), 8 is the side column. Rows count from 0. Kinds: title, legend, screen, choice,
# timer, loop, arrow, section.
DOWN = "↓"
LANES = ["Anxiety", "Low motivation", "Tiredness", "Difficulty focusing", "Don't know where to start", "Not sure"]
FLOW = [
    (0, 1, 8, "title", "Unstuck: what happens on every path"),
    (1, 1, 1, "screen", "A screen"), (1, 2, 2, "choice", "A choice"), (1, 3, 3, "timer", "A timer"), (1, 4, 4, "loop", "Leads back or away"),
    (1, 5, 8, "note", "The numbers are the screen numbers of the \"Every screen\" tab."),

    (3, 1, 6, "screen", "1 · What are you procrastinating on?\n(type the task, press Start)"),
    (4, 1, 6, "arrow", DOWN),
    (5, 1, 6, "screen", "2 · What's keeping you stuck right now?"),
    *[(6, c, c, "arrow", DOWN) for c in range(1, 7)],
    *[(7, c + 1, c + 1, "choice", lane) for c, lane in enumerate(LANES)],
    *[(8, c, c, "arrow", DOWN) for c in range(1, 7)],

    (9, 1, 1, "screen", "3A.1 · Describe what you're feeling (seven options, or your own words) and notice where in your body you feel it"),
    (9, 2, 2, "screen", "3B.1 · Imagine the task is already done. From 1 to 10, how good would that feel?"),
    (9, 3, 3, "screen", "3C.1 · Which quick resets will you do? (stretch, jumping jacks, energetic breathing: any or none)"),
    (9, 4, 4, "screen", "3D.1 · What will you do before you start? (five ways to clear distractions)"),
    (9, 5, 5, "screen", "3E.1 · Picture the very first physical action. Still unsure? Ask someone, or the AI on the next screen"),
    (9, 6, 6, "screen", "3F.1 · Which of these do you think would help most now?"),
    *[(10, c, c, "arrow", DOWN) for c in range(1, 7)],

    (11, 1, 1, "screen", "3A.2 · Is what's worrying you a fact, or your reading of the situation?"),
    (11, 2, 2, "screen", "3B.2 · Is it worth a small time investment to make a little progress right now?"),
    (11, 3, 3, "timer", "3C.2 · One timer per reset picked: stretch 60 s, jumping jacks 30 s, breathing 30 s"),
    (11, 4, 4, "arrow", DOWN), (11, 5, 5, "arrow", DOWN),
    (11, 6, 6, "loop", "To the technique picked (one of the five columns on the left), or straight down to 4"),
    *[(12, c, c, "arrow", DOWN) for c in range(1, 7)],

    (13, 1, 1, "screen", "3A.3 · A reply to that answer, and a line to use if the thought comes back"),
    (13, 2, 2, "screen", "3B.3 · A reply to that answer, and two ways to make starting easier"),
    (13, 3, 3, "screen", "3C.3 · A few quick boosts (cold water, water or caffeine, energetic music)"),
    *[(13, c, c, "arrow", DOWN) for c in range(4, 7)],
    *[(14, c, c, "arrow", DOWN) for c in range(1, 7)],

    (15, 1, 1, "timer", "3A.4 · One deep inhale and one deep exhale (10 seconds)"),
    (15, 2, 2, "arrow", DOWN),
    (15, 3, 3, "screen", "3C.4 · Feeling a little better? If not (3C.5): a very small step, or rest for today (to 11)"),
    *[(15, c, c, "arrow", DOWN) for c in range(4, 7)],
    *[(16, c, c, "arrow", DOWN) for c in range(1, 7)],

    (17, 1, 6, "screen", "4 · One tiny step\n\"What's one tiny step you could take right now that's on the path toward getting this done?\"\nFrom the second round: \"What's the next easy thing you can do in 10 minutes?\" The owl card sits on top from here on."),
    (17, 7, 7, "arrow", "↔"),
    (17, 8, 8, "screen", "4a · ✨ Suggest with AI\nOne idea at a time: \"Use this step\" or \"I'll write my own\", then back to 4."),
    (18, 1, 6, "arrow", DOWN),
    (19, 1, 6, "screen", "5 · Ready to start?\n\"Yes, let's go\", or \"Pick a different step\" (back to 4)"),
    (19, 7, 7, "arrow", "↔"),
    (19, 8, 8, "screen", "5a · Anxiety, first round of a task: \"Will you work on this task now?\"\n\"No, I'm going to keep avoiding it\" leads to 5b: start the timer, pick a smaller step (4), or that's all for today (11)."),
    (20, 1, 6, "arrow", DOWN),
    (21, 1, 6, "timer", "6 · The 10-minute timer\n\"Go do it.\" No buttons: the page moves on by itself."),
    (22, 1, 6, "arrow", DOWN),
    (23, 1, 6, "screen", "7 · Time's up. How did it go?  (a chime plays)"),
    *[(24, c, c, "arrow", DOWN) for c in range(1, 6)],
    (25, 1, 1, "choice", "I've finished this step"), (25, 2, 2, "choice", "I've finished the whole task"), (25, 3, 3, "choice", "I got stuck"),
    (25, 4, 4, "choice", "I didn't get started"), (25, 5, 5, "choice", "Pick a different step"),
    *[(26, c, c, "arrow", DOWN) for c in range(1, 6)],
    (27, 1, 2, "note", "The round counts"),
    (27, 3, 3, "loop", "7a · Getting unstuck: explain it, brainstorm, or ask (a coaching link from the second time). Then back to 4. The round doesn't count."),
    (27, 4, 4, "loop", "Back to 4, with \"Try an even smaller step this time.\" The round doesn't count."),
    (27, 5, 5, "loop", "Back to 4. The round doesn't count."),
    (28, 1, 2, "arrow", DOWN),
    (29, 1, 6, "screen", "8 · Round done\n\"Nice work. You did the hard part.\" The owl grows one stage and the time on the task goes up by 10 minutes."),
    (30, 1, 6, "arrow", DOWN),
    (31, 1, 6, "screen", "9 · When will you use Unstuck next?  (once a day, on the first finished round)"),
    (32, 1, 2, "arrow", DOWN), (32, 3, 4, "arrow", DOWN), (32, 5, 6, "arrow", DOWN),
    (33, 1, 2, "choice", "Tomorrow, at a time I pick"), (33, 3, 4, "choice", "Next time I notice I'm avoiding something"), (33, 5, 6, "choice", "Right now"),
    (34, 1, 2, "arrow", DOWN), (34, 3, 4, "arrow", DOWN), (34, 5, 6, "arrow", DOWN),
    (35, 1, 2, "screen", "9a · Pick the time, then add it to Google Calendar or download a calendar file"),
    (35, 3, 4, "screen", "9b · The plan: \"If I notice I'm avoiding something, then I open Unstuck and do one round.\" Plus the link to bookmark"),
    (35, 5, 6, "loop", "Straight to 4 (or to 1 when the task is finished)"),
    (36, 1, 4, "arrow", DOWN),
    (37, 1, 6, "screen", "10 · What now?"),
    *[(38, c, c, "arrow", DOWN) for c in range(1, 5)], (38, 5, 6, "arrow", DOWN),
    (39, 1, 1, "choice", "Another 10 minutes on this task"), (39, 2, 2, "choice", "Start a different task (a new one, when the task is finished)"),
    (39, 3, 3, "choice", "I'm stopping for now"), (39, 4, 4, "choice", "That's all for today (when the task is finished)"),
    (39, 5, 6, "choice", "🥚 Hatch a new owl (only with a full owl)"),
    *[(40, c, c, "arrow", DOWN) for c in range(1, 5)], (40, 5, 6, "arrow", DOWN),
    (41, 1, 1, "loop", "Back to 4"), (41, 2, 2, "loop", "Back to 1"),
    (41, 3, 3, "screen", "10a · Before you go: what's the very next step on this task? (optional)\nSaved for next time (10b): use it now (4), a different task (1), or that's all for today (11)"),
    (41, 4, 4, "arrow", DOWN),
    (41, 5, 6, "loop", "A new egg, and the grown owl joins \"Owls grown today\". Back to 10."),
    (42, 3, 4, "arrow", DOWN),
    (43, 1, 6, "screen", "11 · That's all for today. Nice work showing up.\n\"Your owl will be here when you come back.\" Then: start with the saved step or continue the task (4), or start a new task (1)."),

    (45, 1, 8, "section", "M · On every screen: the More menu (top right of the card)"),
    (46, 1, 1, "screen", "M1 · Track your progress\nTime on the task, steps finished, an optional time goal (M1a)"),
    (46, 2, 2, "screen", "M3 · Share Unstuck\nCopy link, X, WhatsApp, LinkedIn, Facebook"),
    (46, 3, 3, "screen", "M4 · Get Coaching\nOpens clearerthinking.org/coaching in a new tab"),
    (46, 4, 4, "screen", "M5 · Reset everything\nAsks first, then clears the task, the steps, the time and the owl"),
    (46, 5, 6, "loop", "M2 · Reminder emails\nBuilt, switched off for now (not in the menu yet)"),
]
