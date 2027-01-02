# Bots and recurring routines

Every job that runs on its own for Igor's Clearer Thinking work: what it does, when it fires, where it runs and how to run or pause it. This folder is the index. The code stays where it already lives (scripts in the repository root, workflows in `.github/workflows/`), because the workflows, tests and scripts import each other by those paths.

Last verified: 2026-10-02 (states and last runs below are from that day).

## At a glance

| Bot | What it does | When (UTC) | Runs on | Since | State on 2026-10-02 |
|---|---|---|---|---|---|
| [Accountability partner intros](#accountability-partner-intros) | One intro email a month to each pair of procrastination-workshop opt-ins, a new partner each time, from igor@clearerthinking.org. Round "Jan 4": sent early, on 2027-01-02 (90 intros) | Nothing left to send. The Jan 4 crons (Vercel 16:55 and 17:55 UTC, GitHub hourly) still fire and find every row sent | GitHub Actions + Vercel Cron | 2026-11-26 | Dec 1 round sent (89 intros). Jan 4 round sent on 2027-01-02 from Igor's Mac, at his request (90 intros, 0 failed). A February round is not set up; delete the workflow and the ping route after the last round |
| [Unstuck reminder emails](#unstuck-reminder-emails) | The morning after a day someone finished at least one Unstuck round, emails them that day's progress and a nudge (double opt-in, one-click stop) | Daily 13:00 (Vercel Cron) | Vercel Cron, project unstuck-suggest-api (Igor's personal account) | 2026-12-01 | Built; OFF until Igor sets up Resend (`unstuck/unstuck-suggest-api/README.md`) |
| [Task bot](#task-bot) | Carries out instructions Igor emails to his +claude address (beehiiv unsubscribe, Stripe cancel at period end, Gmail drafts) and logs them on /tasks | Within a minute of each task email (Vercel Cron check), plus the throttled schedule | GitHub Actions + Vercel Cron | 2026-11-18 | Live on the schedule; waiting on Igor to run `bots/set_task_bot_secrets.sh` (page password, GitHub token for the fast start, Stripe write key) |
| [Task runner on the Mac](#task-runner-on-the-mac) | Carries out emailed tasks about any project in the Claude folder with Claude Code on Igor's Mac; local work at once, anything outward after his yes | Every minute while the Mac is awake | launchd on Igor's Mac | 2026-12-20 | Installed 2026-12-20 but PAUSED on macOS's two permission questions (Documents, Downloads): it switches itself on once Igor clicks Allow; `bash bots/install_task_mac.sh --status` says where it stands |
| [Inbox drafter](#inbox-drafter) | Leaves a reply draft in Gmail for each new email from a person that needs one (never sends) | Daily 6 AM Sao Paulo (09:00 UTC, Vercel Cron), throttled schedule as fallback | GitHub Actions + Vercel Cron | 2026-11-29 | Paused 2026-12-06 (Igor) |
| [UQP researcher outreach send](#uqp-researcher-outreach-send) | Sends 10 "UQP researcher outreach" Gmail drafts per weekday (temporary) | Weekdays hourly 14:30-21:30 (sends from 9:30am ET) | GitHub Actions | 2026-11-12 | Active until the 90 remaining drafts are gone (Nov 25); delete afterwards |
| [Daily site health check](#daily-site-health-check) | Six checks of the CT site; emails only when one does not pass | Daily 10:00 | GitHub Actions | 2026-10-01 | Active. Only run so far (manual, 2026-10-01) reported failed sign-up links on /plus and /coaching |
| [All Articles hub sync](#all-articles-hub-sync) | Keeps the Wix "All Clearer Thinking Articles" post in step with the sitemap | Mondays 12:20 | GitHub Actions | 2026-09-30 | Active. Two manual runs passed; first scheduled run 2026-10-05 |
| [Navigator subscribers sync](#navigator-subscribers-sync) | Upserts CT+ Navigator subscribers from Stripe into a Google Sheet | Every 15 min (nominal) | GitHub Actions | 2026-09-09 | Active, passing |
| [Stripe cancellations email](#stripe-cancellations-email) | Weekly email of CT+ cancellations | Fridays 11:10 | GitHub Actions | 2026-08-30 | Active. Last run 2026-09-25 passed |
| [SEO advisor email](#seo-advisor-email) | SEO expert email from Search Console and Ahrefs | Manual only | GitHub Actions | 2026-08-30 | Schedule removed 2026-09-01. Last run 2026-09-01 |
| [Granola meeting-notes sync](#granola-meeting-notes-sync) | Copies Igor's Granola meeting notes, encrypted, into `advisor_memory/meetings/` for the letter and the bots | Daily 08:30, 12:30, 16:30, 20:30 Sao Paulo time | launchd on Igor's Mac | 2026-11-23 | Working since 2026-11-26 (Full Disk Access granted to Python.app, job now starts that app directly; first sync ever that day) |
| [Notion pages sync](#notion-pages-sync) | Copies Igor's Notion planner pages (his "Personal" workspace) and the list of team docs edited lately (the "Clearer Thinking Notion" workspace), encrypted, into `advisor_memory/notion/` for the letter | Daily 07:45 and 19:45 Sao Paulo time | launchd on Igor's Mac | 2026-12-21 | Reads two workspaces since 2026-12-21 evening. The team half works; the "Personal" half waits for Igor to sign in once (`claude mcp login notion-personal`), and until then every run fails and stores nothing |
| [Claude folder backup](#claude-folder-backup) | Uploads one full copy of Igor's master Claude folder (`~/Documents/Claude`) plus Claude Code's own files to his Google Drive | Daily 11:00 Sao Paulo time, 16:00 as second chance | launchd on Igor's Mac | 2026-12-21 | Working since 2026-12-21 (first backup 747 MB, downloaded back and compared with the disk that day). No backup on 2026-12-23; a run that starts while the Mac sleeps gets through since the fix of 2026-12-26 |
| [Weekly growth-advisor letter](#weekly-growth-advisor-letter) | Friday letter: results, the week's work, next priorities; Wednesday preflight of its credentials | Fridays 11:00 (preflight Wednesdays 11:00) | GitHub Actions | 2026-06-14 | Working since 2026-10-08 (`CLAUDE_CODE_OAUTH_TOKEN` set; no letter was written 2026-09-04 to 2026-10-02) |
| [Weekly read email](#weekly-read-email) | Monday email with one thing worth reading, a reflection for Igor's work at Clearer Thinking and a short radar of the week, after a broad web search | Mondays 08:00 (05:00 Sao Paulo) | GitHub Actions | 2026-12-22 | Active. First edition sent on 2026-12-22 by a manual run (52 searches, 30 pages opened); first scheduled run 2026-12-28 |
| [Google Ads agent](#google-ads-agent) | Runs the Clearer Thinking Google Ads account by itself toward newsletter subscribers who open: budgets, countries, searches, placements, creative and the tracking tag, inside limits written in code. Two hard rules from Igor: at most $50 a day, and every change emailed with its reason | Twice a day, 11:30 and 17:30 (daily watch); the first run of a Monday is the weekly cycle; creative step every 28 days | GitHub Actions | 2026-12-22 | Live (`ADS_AGENT_LIVE` = 1), acting without approval since 2026-12-24. Changes so far: the campaign's eight countries restored and its tracking tag completed, both 2026-12-24 |
| [Advisor reply handler](#advisor-reply-handler) | Answers Igor's email replies to the letter and to the weekly read with live data | Every 5 min (nominal) | GitHub Actions | 2026-06-14 | Active, passing |
| [Dashboard snapshot](#dashboard-snapshot) | Refreshes the data behind the Vercel dashboard | Every 30 min (nominal) | GitHub Actions | 2026-05-26 | Active, passing |
| [Newsletter ratings email](#newsletter-ratings-email) | Monday email with the newsletter ratings | Mondays 15:00 | Vercel cron, separate project | Sep 2026 | Not checked from here |

## Three things that apply to all of them

- **GitHub throttles scheduled workflows on this repository.** A cron written as every 5 or 30 minutes really fires 5 or 6 times a day, and a daily or weekly job lands a few hours late. Tightening the cron does nothing. Anything that needs real freshness uses a webhook or `workflow_dispatch`.
- **Scheduled workflows only run from `main`**, so a change to a bot takes effect once it is on `main`.
- **Secrets never live in this folder or in the code.** The GitHub bots read repository secrets (same names as `.env`); the cloud routines use claude.ai connectors. The repository is public.

## Everyday commands

GitHub Actions bots, from the repository root:

```
gh workflow run <file>.yml                     # run now
gh run list --workflow <file>.yml --limit 5    # recent runs
gh run view <run-id> --log-failed              # why a run failed
gh workflow disable <file>.yml                 # pause (enable to resume)
```

Cloud routines: https://claude.ai/code/routines (run now, pause, edit the prompt, see past runs). They can be paused but not deleted through the API; deleting is done on that page. From Claude Code, ask for the routine by name.

## Claude cloud routines

None are scheduled right now (checked 2026-10-02).

### Weekly growth-advisor letter as a routine (optional)

The Friday letter can also run as a cloud routine instead of through GitHub Actions. It is documented in [ADVISOR_ROUTINE.md](ADVISOR_ROUTINE.md) and is not set up as a routine today; the GitHub workflow below is the live path.

## GitHub Actions bots (this repository)

### Accountability partner intros

- **Does:** introduces the people who asked for an accountability partner at the Overcoming Procrastination workshop, once a month, women with women and men with men, nobody with the same partner twice. A round has three steps, all in `accountability_pairs.py` (`ROUNDS` holds each round's send time, provisional tab and intro text):
  - `match` keeps every pair of the round's provisional tab in the private pairing sheet whose two people are still opted in and never met, pairs the others (Claude reads their projects; word-overlap fallback), and writes the tab "<round> (to send)". Left out: every address on the "Not paired" tab, test addresses, addresses beehiiv marks invalid.
  - `draft` (rounds from Jan 4 on) leaves one Gmail draft per pair under the label "Accountability intros (<round>)", From igor@clearerthinking.org, To the two (or three) people only, and writes the draft's id in the row.
  - `send` sends each row once, from the round's send time and for three days after, and stamps "Sent at". A row with a draft sends that draft, so Igor's edits to it go out; a row without one gets an email built from the round's text.
- **Round "Dec 1":** sent on 2026-12-01, 89 intros (two pairs held).
- **Round "Jan 4":** matched and drafted on 2026-12-26 (90 pairs, 180 people, text `bots/accountability_intro_email_jan.txt`). It was set to send on Jan 4, 2027 at 12pm US Eastern (17:00 UTC) and went out two days early instead, on 2027-01-02 from 12:58 to 13:01 UTC, on Igor's word ("Send the emails today, instead of Jan 4"): 90 intros, 0 failed, every row stamped, no draft left, his summary email sent. The Jan 4 starts are still in place and find nothing to send: the Vercel Cron route `frontend/app/api/accountability-ping` at 16:55 and 17:55 UTC and the workflow's own schedule (hourly until 04:00 UTC).
- **To send a round before its time:** the workflow cannot (it passes `--now` only to a dry run, so a dispatched send before the round's time answers "not time to send"). Run it on the Mac: `send --round "<round>" --now`, with `local_ipv4.force_ipv4()` called first, because Python's Google calls hang on this Mac's IPv6 route. Run the dry run first.
- **To hold or change something before a send:** untick "Send" on the pair's row, or delete its draft (a row whose draft is gone is not sent). To take a person out, add the address to the "Not paired" tab: the send skips that row, and the partner gets no intro that month. A draft whose recipients were changed by hand is not sent either (the sheet is the record of who met whom). To change the wording of every draft: edit the round's text file and run `draft --force`. Igor gets a summary email after the send, with the rows that were not sent and why.
- **Replies:** people answer to igor@clearerthinking.org. A "stop" is an opt-out and is not picked up automatically: add the address to "Not paired". While Igor's Gmail auto-reply is on, each reply to him produces an "Undelivered Mail Returned to Sender" notice: that is the auto-reply bouncing off the forwarding address (`SRS0=...@clearerthinking.org`), not a participant's address failing. None of the 89 December intros bounced.
- **Code:** `accountability_pairs.py` (rules and safety checks in its docstring; tests in `tests/test_accountability_pairs.py`), workflow `accountability-pairs.yml`, secret `ACCOUNTABILITY_SHEET_ID`.
- **Try it safely:** `gh workflow run accountability-pairs.yml -f step=send -f round="Jan 4" -f dry_run=true` decides every row and sends nothing (locally: `python accountability_pairs.py send --round "Jan 4" --now --dry-run`). `-f step=test -f round="Jan 4"` builds a "Jan 4 (preview)" tab and sends ONE sample email to Igor's +qa address; delete the preview tab afterwards.
- **Where failures show up:** a red run (GitHub emails Igor); a failed send leaves "Sent at" empty and a later run retries it. Stop it all with `gh workflow disable accountability-pairs.yml`.

### Task bot

- **Does:** Igor forwards an email to his `+claude` Gmail address with an instruction on top; the bot makes the account changes (beehiiv unsubscribe, Stripe cancel at period end), leaves any emails to other people as Gmail drafts, replies in the thread with what it did and logs the task in a private Google Sheet shown at https://growth-advisor-clearerthinking.vercel.app/tasks (password-protected). Only mail Gmail filed as sent by Igor's own account is obeyed. Never logs names, addresses or email text (the Actions logs are public).
- **Code:** `task_bot.py`, `task_actions.py` (actions + safety limits), `task_log.py`, workflow `task-bot.yml`, and the every-minute check `frontend/app/api/task-bot-ping` (Vercel Cron in `frontend/vercel.json`), which asks Gmail whether a task email is waiting and starts the workflow. Full guide, setup and limits: [TASK_BOT.md](TASK_BOT.md).
- **Try it safely:** `python task_bot.py --dry-run` (reads pending task emails, looks things up for real, simulates every change, prints the report; local only).
- **Where failures show up:** the task's row turns "Failed" or "Needs you", the bot's reply in the thread says why, and a run with a failed task ends red.

### Inbox drafter

- **Does:** every morning looks at the inbox mail of the last two days that a person wrote to Igor (no newsletters, automated senders, his own mail or bot mail; threads he already answered or already have a draft are skipped), gathers context (advisor memory, dashboard data tools, meeting notes, earlier emails with that person) and leaves a reply DRAFT inside the conversation, or skips mail that needs no reply. Straightforward and succinct; gaps only Igor can fill are marked `[IGOR: ...]`. It never sends anything and sends no summary (Igor's choice, 2026-11-29). Threads with a draft get the label "Claude drafts"; every message it looked at gets the hidden label "Claude drafts/Checked" BEFORE the model runs, so nothing is drafted twice. Max 30 threads a run.
- **Code:** `inbox_drafter.py` (tests `tests/test_inbox_drafter.py`), workflow `inbox-drafts.yml`, trigger `frontend/app/api/inbox-drafts-ping` (Vercel Cron `0 9 * * *` in `frontend/vercel.json`). The email voice is `task_actions.DRAFT_VOICE`, shared with the task bot. The model has read-only tools only; the code builds every draft as a reply to the thread's latest sender.
- **Try it safely:** `python inbox_drafter.py --dry-run` (decides and prints the drafts; labels and creates nothing; local only). To redo a thread, remove its "Claude drafts/Checked" label.
- **Pause:** `gh workflow disable inbox-drafts.yml` (the Vercel ping then fails harmlessly). PAUSED since 2026-12-06 at Igor's request; resume with `gh workflow enable inbox-drafts.yml`.

### UQP researcher outreach send

- **Does:** sends the Unanswered Questions in Psychology Prize outreach drafts in Igor's Gmail (label "UQP researcher outreach", From igor@clearerthinking.org), oldest-first, topping up to 10 per weekday between 9:30am and 5pm ET; skips Nov 26-27. Igor sent the first 10 by hand on 2026-11-12; the remaining 90 run Nov 13-25. Never logs recipients (the Actions logs are public).
- **Code:** `uqp_draft_sender.py`, workflow `uqp-outreach-send.yml`. Pause with `gh workflow disable uqp-outreach-send.yml`; retire both files once the label has no drafts left.
- **Try it safely:** `gh workflow run uqp-outreach-send.yml -f dry_run=true` (lists what it would send, sends nothing).

### Daily site health check

- **Does:** checks GA4 events, the top tools' events, the menu pages, the Sign Up links on /plus and /coaching, the Stripe checkout for each tier, and beehiiv sign-ups. Emails only when a check does not pass, plus a weekly summary on Mondays. A run with a failed check ends as "failure" on purpose.
- **Code:** `site_health_check.py`, workflow `site-health-check.yml`.
- **Try it safely:** `python site_health_check.py --dry-run` (add `--only links,checkout` for a subset).

### All Articles hub sync

- **Does:** compares the sitemap with the live Wix blog post that links every article, republishes only when something changed, and emails either way.
- **Code:** `wix_publish_hub.py --sync`, workflow `wix-hub-sync.yml`. The workflow commits the title cache in `reports/` back to the repository.
- **Try it safely:** `python wix_publish_hub.py --dry-run`.

### Navigator subscribers sync

- **Does:** lists every CT+ Navigator subscriber from Stripe and upserts them into the Google Sheet by subscription ID. Columns to the right of the ones it owns are Igor's and are never touched.
- **Code:** `stripe_navigator_subscribers.py --sheets --no-csv`, workflow `navigator-sheet-sync.yml`.
- **Careful:** `--rebuild` is the destructive path; the workflow never passes it.

### Stripe cancellations email

- **Does:** emails the week's CT+ cancellations every Friday.
- **Code:** `stripe_cancellations_report.py`, workflow `stripe-cancellations-email.yml`.
- **Try it safely:** `python stripe_cancellations_report.py --dry-run`.

### SEO advisor email

- **Does:** an SEO expert email built from Search Console and Ahrefs data. The monthly schedule was removed on 2026-09-01 at Igor's request; it runs only when started by hand.
- **Code:** `seo_advisor.py`, workflow `seo-advisor-email.yml`.
- **Try it safely:** `python seo_advisor.py --dry-run`.

### Weekly growth-advisor letter

- **Does:** gathers GA4, Stripe, beehiiv, Search Console and Ads data plus the advisor's memory (including the week's Granola meeting notes and the copy of Igor's Notion pages), writes the Friday letter with headless Claude Code and emails it through the Gmail API, filed in the inbox as unread.
- **Code:** `weekly_advisor.py`, workflow `weekly-advisor-email.yml`. Needs the `CLAUDE_CODE_OAUTH_TOKEN` secret: run `bash bots/set_claude_token.sh` in a terminal (mints, tests and saves the token with no copy-paste; manual pastes failed twice on 2026-10-08). `gh secret list` shows whether it exists.
- **Preflight (Wednesdays):** the same workflow runs `python weekly_advisor.py --preflight`, one cheap live call per credential the letter depends on (Claude login, memory key, GA4, Stripe, beehiiv, Search Console, Gmail, and whether the Granola sync and the Notion sync each ran in the last 3 days). It emails only when one fails, with the fix, two days before the letter. Run it by hand with `gh workflow run weekly-advisor-email.yml -f preflight=true`.
- **Where failures show up:** when Claude cannot write the letter, the email still goes out with the subject "NO LETTER, numbers only", the reason and fix at the top and the week's raw numbers below, and the run ends as "failure" so GitHub sends its own alert. A single failed data source only adds "PARTIAL" to the subject and the run stays green.
- **Try it safely:** `python weekly_advisor.py --dry-run` (add `--preflight` for the credential test).

### Weekly read email

- **Does:** every Monday sends Igor one reading suggestion (an article, an analysis, research, a book or a video), a reflection that ties it to his work, one small move, a radar of two to four other items and what was left out. Subject "Weekly read: ...", filed in the inbox as unread. His brief (2026-12-21): Clearer Thinking's internal strategy, its market landscape, his skills and priorities; specific and high-value, nothing superficial; product, marketing, the creator economy; someone looking very broadly; a broad search before every send.
- **How, and why in three steps:** three headless Claude Code calls. PLAN (no tools) reads his private context (durable memory, the week's session digests, meeting notes, the Notion copy) and returns up to 10 short search angles. RESEARCH (WebSearch and WebFetch only) gets public material only (who Clearer Thinking is, `GOALS.md`, the angles, the links already sent) and returns a dossier of candidates it opened. WRITE (no tools) gets the private context, the goal figures from `frontend/public/snapshot.json` and the dossier, and writes the email. The session that reads the open web never holds his notes, and the one that holds them cannot open a URL, so a page that tries to steer the research has nothing private to reach.
- **What the script checks itself:** no edition unless the research made at least 6 searches and opened at least 4 pages (tried twice); the footer's counts come from the session's own tool record, and a page that answered with a bot check or a refusal does not count as opened; every link in the email is checked against that record and one the research never opened is named in the footer; the goal figures leave out two that mislead (GA4 users, which count opened emails, and the list size) and carry a note on which periods may be compared; an edition over 650 words is sent back once to be cut (the writer runs about 15% over whatever length it is told); em dashes are removed in code; each edition is appended to the encrypted log `advisor_memory/reading/log.json.enc` and pushed, so later editions do not repeat a link.
- **Code:** `weekly_reading.py` (tests in `tests/test_weekly_reading.py`), workflow `weekly-reading-email.yml`. Same secrets as the Friday letter's Claude, memory and email parts; no data credentials.
- **Changing it:** Igor replies to an edition with what to change (length, topics, tone); the reply handler saves it to the advisor's durable memory, which the next editions read. The cadence is the workflow's cron line (he first asked for a daily email on 2026-12-21, then for a weekly one on 2026-12-22); the sections and the selection rule are `WRITE_SYSTEM`.
- **Where failures show up:** when no edition can be written, an email "Weekly read, <date>: NO EDITION" says what broke and how to fix it, and the run ends red. A failed planning step only falls back to the standing search angles and says so in the footer.
- **Try it safely:** `.venv/bin/python weekly_reading.py --dry-run` on the Mac prints the angles, the dossier and the email, and sends and logs nothing (about 10 minutes). `gh workflow run weekly-reading-email.yml -f dry_run=true` tests the cloud path without printing the text (the Actions logs are public); without the flag it sends a real edition.

### Google Ads agent

- **Mandate (Igor, 2026-12-24):** optimise the account continuously and without his approval, thinking short and long term, creative and tracking tag included. Two hard rules: spend is limited to $50 a day, and every change is emailed to him with its reason. Nothing is asked of him any more; the email section "Only you can do" holds what the agent has no way to do itself (a campaign it does not manage, a beehiiv setting).
- **Goal (Igor, 2026-12-22):** newsletter subscribers who open the emails. Each managed campaign is judged on the people it added to the beehiiv list (found by its `utm_campaign` tag) and on whether they open, against people who signed up on a tool without an ad on the same days. Google's own conversion count is shown but never decides anything. A campaign, or a country, whose subscribers open at under half the organic rate fails the quality floor.
- **Rhythm:** DAILY watch (twice a day): keeps the account inside the $50 cap, pauses a campaign that keeps spending while sign-ups have stopped for 3 days, applies a campaign's country list the first time, completes the tracking tag, takes a tag change back if sign-ups stop reaching the list, says when a campaign almost stops showing ads; it emails only when it acted or found something. WEEKLY cycle (first run of a Monday, always emails): the quality reading per campaign and per country, country changes, budget moves, brand and irrelevant searches blocked, unsuitable placements excluded. Every 28 days the weekly cycle also pauses the weakest asset of each kind and writes new headlines into free places, unless the campaign fails the quality floor or its current set-up is under 14 days old (the step then comes back the next week). Weekly, not daily, because Google asks for two weeks before judging a change and search-term and conversion data lag by days.
- **The $50 rule:** `TOTAL_DAILY_BUDGET_CAP` in `ads_config.py` (a test fails if it is raised above 50). It counts every enabled campaign of the account, managed or not. No change may raise a budget past it, and if someone enables another campaign the agent cuts its own budgets the same run (down to $5 each at most) and names the campaign it cannot touch. It is a cap on daily budgets: Google may spend up to twice a budget on a single day and evens it out over the month (about $1,520 a month at $50).
- **The email rule:** every applied change is marked "not reported" in the ledger until an email naming it went out. If the email fails, the run ends red (GitHub emails Igor) and the next run's email lists the change under "Changes from earlier runs that no email reached".
- **Countries:** `countries` in `ads_config.py` is the proven list (the eight of autumn 2026), applied once. `candidate_countries` are the ones the agent may test: two at a time, only while the campaign passes the floor and nothing else is waiting to be judged. Each country is then kept or dropped on its own subscribers: dropped when they fail the floor and the independent count of who opened anything agrees (a dropped country is not brought back by the agent, so it wants both readings), or when a country still on test takes over 35% of a week's spend. A failing campaign that reaches beyond its list is cut back to it. It never adds a country from outside the two lists and never leaves a campaign with no country (which Google reads as worldwide). At most two single-country changes per 28 days. Switch the tests off with `"country_tests": False` in `LEVERS`.
- **The tracking tag:** beehiiv stores no country and only three UTM fields, so since 2026-12-24 the landing URL's `utm_campaign` is the campaign's tag followed by what Google fills in per click: `<tag>__{loc_physical_ms}__{device}__{assetgroupid}` (place of the click, device, asset group). `ads_cohorts.parse_tag` reads it; the part before the first `__` is still the campaign, so old and new sign-ups count together. Country decisions start once 80% of a reading's subscribers carry a place. Changing the URL sends the asset group through Google's review.
- **Budgets:** moved toward the campaign with the cheapest readers; a lone failing campaign with no country fix left loses 20% (never under $5); a passing campaign that Google marks as limited by budget gains up to 20% while the account is under the cap. One move per campaign per 14 days.
- **Other limits (all in `ads_actions.py`, in code, not in a prompt):** negative keywords (phrase or exact only, 10 a week, never one that would block searches bringing over 2% of sign-ups), account-level placement exclusions (25 a week, never Google's own surfaces), one campaign pause a day and only by the no-sign-ups rule, 4 asset pauses and 3 new text assets per 30 days (any `copy_lint.py` finding rejects the text), one tag change per asset group per 90 days. It cannot create or delete a campaign or change bidding, conversion goals or audiences: no action exists for those. It does not upload subscriber data to Google (that needs Igor's explicit yes).
- **Who decides what:** arithmetic is in `ads_rules.py` (pure functions). The model (headless Claude Code, no tools) is asked only about language: is this search a mismatch, is this placement unsuitable, write a headline, sum the run up. It returns proposals; `ads_actions.validate` decides. Every change is undoable and written, with its reason and evidence, to the encrypted ledger `advisor_memory/ads/ledger.json.enc`, which the email is built from.
- **Code:** `ads_agent.py` (runs and reports), `ads_rules.py`, `ads_actions.py`, `ads_cohorts.py` (the subscriber-quality reading), `ads_data.py` (read-only queries), `ads_config.py` (the part meant to be edited: campaigns, their tags, the two country lists, the cap, one switch per kind of change), `beehiiv_walk.py`; tests `tests/test_ads_*.py` and `tests/test_beehiiv_walk.py`; workflow `ads-agent.yml`.
- **Adding a campaign:** give it its own `utm_campaign` tag in the final URL (no `__` in it), then add it to `CAMPAIGNS` in `ads_config.py`. An enabled campaign that is not listed is reported and never touched, and its budget counts against the cap.
- **Stop, undo, report only:** `gh workflow disable ads-agent.yml` stops it. `gh variable delete ADS_AGENT_LIVE` keeps the reports and stops the changes (every run becomes a dry run). `.venv/bin/python ads_agent.py --undo N --live` (or `gh workflow run ads-agent.yml -f undo=N`) reverses change N of the ledger; `--status` lists the last changes.
- **Where failures show up:** a change Google refuses is listed in the email and the run ends red; so does a run whose email could not be sent; a failed model step skips only that step and is named under Notes; a run that cannot read the account ends red (GitHub emails Igor).
- **Try it safely:** `.venv/bin/python ads_agent.py --weekly --creative --dry-run --no-email --show` on the Mac reads everything, has Google validate each change without applying it, prints the report and leaves no trace (about 5 minutes; the first Google connection alone takes over a minute on this Mac). `gh workflow run ads-agent.yml -f mode=daily -f dry_run=true` tests the cloud path.

### Advisor reply handler

- **Does:** picks up Igor's replies to the letter and to the weekly read and answers them with live data tools; can also save something to the advisor's memory (feedback on either email goes there). A message matched only by the words "Weekly read" in its subject is answered only when its thread holds one of our editions, since other senders use that phrase.
- **Code:** `advisor_reply.py`, workflow `advisor-reply.yml`.
- **Try it safely:** `python advisor_reply.py --dry-run`.

### Dashboard snapshot

- **Does:** writes `frontend/public/snapshot.json`, which the dashboard at https://growth-advisor-clearerthinking.vercel.app/ reads, and commits it.
- **Code:** `fetch_snapshot.py`, workflow `fetch-snapshot.yml`. No dry-run flag: running it locally rewrites the snapshot file.

## In another project

### Newsletter ratings email

A Monday 12:00 São Paulo email with the newsletter rating results, sent by a Vercel cron in the separate `ct-newsletter-ratings` project (its README has the details).

## On Igor's Mac

### Task runner on the Mac

- **Does:** the Mac half of the email task bot. The cloud bot hands over every task that is not a Clearer Thinking account action (first word "mac", a follow-up in a Mac thread, or its own judgement) by labelling the email "Claude tasks/For Mac"; `task_mac.py` picks it up, runs Claude Code in the master folder and replies in the thread. Local work is free, anything that leaves the Mac waits for Igor's yes, a forwarded email is read-only until his yes, and it never sends email.
- **Code:** `task_mac.py`, `task_mac_guard.py` (the permission hook that enforces the phases), installer `bash bots/install_task_mac.sh` (`--status`, `--remove`), which builds the launcher `bots/task_mac_launcher.c` (the program macOS gives the folder permissions to; the guide says why). Switch: repository variable `TASK_MAC_ENABLED`. Guide, limits and fixes: [TASK_BOT.md](TASK_BOT.md#tasks-for-your-mac-any-project-in-the-claude-folder).
- **Why the Mac:** the task is "work in my folder", and the folder, its repositories and Claude Code's connectors exist only there. So it runs only while the Mac is awake; a task sent meanwhile waits (status "Waiting for your Mac") and starts on wake.
- **Where failures show up:** the reply in the thread, the task's row on the Tasks tab, and `<master folder>/.claude/task-mac/task_mac.log` (local).

### Granola meeting-notes sync

- **Does:** asks headless Claude Code, allowed only Granola's two read tools through the claude.ai connector, for the meetings of the last 3 days, writes one Fernet-encrypted file per meeting to `advisor_memory/meetings/` and pushes. The Friday letter reads the week's notes; the reply bot and the email task bot get a `meeting_notes` tool. Commit messages carry counts only, never titles or names.
- **Why the Mac:** GitHub Actions has no claude.ai connectors, Granola's API key needs its Business plan, and Granola's local cache is encrypted. So it only runs while the Mac is awake (a missed run fires on wake), and the free Granola plan limits it to the last 30 days.
- **Code:** `granola_sync.py`; schedule written and loaded by `bash bots/install_granola_sync.sh` (`--remove` uninstalls). macOS blocks background jobs from `~/Documents` until the Command Line Tools `Python.app` (`/Library/Developer/CommandLineTools/Library/Frameworks/Python3.framework/Versions/3.9/Resources/Python.app`) is in System Settings > Privacy & Security > Full Disk Access; without it the log shows `Operation not permitted`. The grant only counts when launchd starts that app's own binary: the venv's `python` is a small Apple launcher that macOS identifies by its own path, so the installer points the job at `Python.app/Contents/MacOS/Python` and names the venv in `__PYVENV_LAUNCHER__` (same result as the launcher, same packages).
- **Give Python Full Disk Access (one time, about a minute):**
  1. Open System Settings > Privacy & Security > Full Disk Access (or run `open "x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles"`).
  2. Show the app in Finder: `open -R /Library/Developer/CommandLineTools/Library/Frameworks/Python3.framework/Versions/3.9/Resources/Python.app`
  3. Drag the Python icon from that Finder window into the Full Disk Access list, confirm with Touch ID or the Mac password, and leave its switch on.
  4. Check it: `launchctl kickstart gui/$(id -u)/com.clearerthinking.granola-sync`, then `tail -3 .claude/granola_sync.log` should end with a `[granola ...]` line and no `Operation not permitted`.
  This lets background jobs that use this Python read every folder, which is why macOS asks for it by hand. Igor granted it on 2026-11-26 and the job has run clean since 12:05 that day. If it is ever found unloaded again (it was that morning, with no reboot since the install), `bash bots/install_granola_sync.sh` loads it.
  To see why macOS refuses something: `/usr/bin/log show --last 1m --info --predicate 'subsystem == "com.apple.TCC"'` right after a run (in zsh, plain `log` is a shell builtin and prints nothing useful). The lines name the program macOS holds responsible and the reason.
- **Sync right now, without the schedule:** `.venv/bin/python granola_sync.py` from Terminal or Claude Code (both already have access to the folder). This alone clears the preflight warning for three days.
- **Try it safely:** `.venv/bin/python granola_sync.py --dry-run` (lists the meetings, writes nothing); `--days 30` backfills.
- **Where failures show up:** `.claude/granola_sync.log`; the Friday letter turns PARTIAL and the Wednesday preflight emails when the last sync is over 3 days old. A run that never reaches Granola (connector missing) fails instead of reporting "0 meetings".

### Notion pages sync

- **Does:** copies two things out of Igor's Notion for the Friday letter, from his two workspaces. First, every top-level page of the Private section of each workspace, whole: his planner (Brain Dump, one page per weekday, For Next Week), which he keeps in the workspace "Personal" since 2026-12-21. Second, from the Docs database of the team's workspace "Clearer Thinking Notion", the list of pages edited in the last 7 days (title, when, who), without their content. Everything goes into ONE Fernet-encrypted file, `advisor_memory/notion/snapshot.md.enc`, rewritten and pushed only when something changed. The letter compares the planner with what the week's sessions, email and meetings show, and starts its priorities from his own "For Next Week" list. Personal errands on those pages are copied too (encrypted) and the letter is told to leave them out.
- **Why the Mac:** GitHub Actions cannot reach Notion. Igor's Notion login is the sign-in of the Notion MCP server in Claude Code on this Mac; an API token would need a workspace integration plus every private page shared with it by hand. So it only runs while the Mac is awake (a missed run fires on wake).
- **Two workspaces, two logins:** one Notion sign-in covers ONE workspace, chosen on Notion's consent page. So Claude Code holds one user-level entry per workspace, both pointing at the same Notion address: `notion` (signed in to "Clearer Thinking Notion") and `notion-personal` (to be signed in to "Personal"). `.venv/bin/python notion_sync.py --add-logins` creates a missing entry (the installer runs it); signing in is by hand, once per entry: `claude mcp login notion-personal` in Terminal, then pick the workspace "Personal" on Notion's page. Each run first asks Notion which workspace the login is in and refuses a login that is in the wrong one. The copy is all or nothing: if either workspace cannot be read, nothing is stored, so the letter never gets a copy that silently lacks the planner.
- **How it reads:** one headless Claude Code session per workspace, with that workspace's Notion entry alone and only five read tools allowed (who am I, list pages, fetch, query a database, list users). The model is a courier: it makes a fixed list of calls and the script takes the pages straight from the tool results, so nothing is retyped or summarised. A run in which a listed page was not fetched is refused, not stored.
- **Code:** `notion_sync.py`; schedule written and loaded by `bash bots/install_notion_sync.sh` (`--remove` uninstalls). Same Python.app arrangement as the Granola job above, so it needs no new macOS permission. To list the recent edits of another team database, add it to its workspace's `databases` in `WORKSPACES` in the script (it needs a last-edited-time and a last-edited-by property); a third workspace is one more entry there plus its own login. The team's workspace is not on Notion's Business plan, so "everything edited this week" cannot be searched across the workspace: only named databases can.
- **Sync right now, without the schedule:** `.venv/bin/python notion_sync.py` from Terminal or Claude Code. This alone clears the preflight warning for three days.
- **Try it safely:** `.venv/bin/python notion_sync.py --dry-run` (lists the pages read and their sizes, writes nothing).
- **Where failures show up:** `.claude/notion_sync.log`; the Friday letter turns PARTIAL and the Wednesday preflight emails when the last sync is over 3 days old. "never read the page list of ..." in the log means that workspace's sign-in is missing or expired, and "is signed in to X, not Y" means the wrong workspace was picked: the line gives the exact `claude mcp login ...` command and the workspace to choose. A team database that cannot be read does not block the planner: the copy says "could not be read this time" and the run exits 1.

### Claude folder backup

- **Does:** once a day packs the whole master folder (`~/Documents/Claude`: every project, every `.git`, every `.env`) into one `claude-folder-backup-<date>_<time>.tar.gz` and uploads it to the Drive folder "Claude folder backups" in Igor's Google account (My Drive, top level), private to him. With `--with-claude-home` (how it is installed) it also packs Claude Code's own files from `~/.claude`: the global `CLAUDE.md`, settings, user-level skills, scripts and this folder's memory notes, under `claude-home/`. Chat history is not included. After the upload it compares size and MD5 with what Drive stored, and only then moves old backups to Drive's trash.
- **Left out, because they are rebuilt:** `node_modules`, `.venv`, `venv`, `__pycache__`, `.next`, `.pytest_cache`, `.turbo`, `.parcel-cache`, the `dist` folder of Node projects, and `.DS_Store`. On 2026-12-21 that took 4.6 GB down to 1.7 GB, 747 MB compressed.
- **Kept in Drive:** every backup of the last 30 days, plus the first backup of each of the last 12 months (about 30 GB once full). Only files named like a backup, in that one folder, are ever moved to the trash.
- **Not encrypted (Igor's choice, 2026-12-21):** the archive holds API keys, login tokens and subscriber and respondent data in readable form, so anyone who gets into his Google account can read them. To switch: `bash bots/install_folder_backup.sh --encrypt` creates a passphrase in the macOS Keychain (item `claude-folder-backup`) and encrypts every later backup with AES-256; he must then keep a copy of that passphrase outside the Mac.
- **Why the Mac:** the files are only there. The job fires at 11:00 and 16:00, the first run of the day makes the backup and any later run that day does nothing. A day with the Mac switched off has no backup.
- **A sleeping Mac (fixed 2026-12-26):** launchd starts a missed run at the next wake, and that includes the background wakes of a Mac that stays asleep (about 45 seconds every 15 minutes on mains power, 2 seconds now and then on battery). So a run holds the Mac awake until it ends (`caffeinate -i -s`: `-s` is the one that holds a background wake, and it only counts on mains power), waits for a network that is not up yet, and goes on with an upload whose connection died from the last byte Drive has (`patiently` in the code: waits of 2 to 60 seconds, gives up after 10 failures in a row with no byte gained in between). Before that fix a run that started in such a wake was lost: no backup on 2026-12-23 (two 2-second wakes on battery, no network, and the failure email could not leave either) and two "Broken pipe" failures on 2026-12-26 (the Mac went back to sleep mid-upload). To see whether the Mac was asleep at a given time: `pmset -g log | grep -E ' (Sleep|Wake|DarkWake)  '`.
- **Code:** `folder_backup.py`; schedule written and loaded by `bash bots/install_folder_backup.sh` (`--status` shows the mode and what is in Drive, `--remove` uninstalls and leaves the backups alone; a reinstall keeps the mode it has). Same Python.app arrangement as the Granola job above, so it needed no new macOS permission. Google login: the task bot's Drive token (`secrets/taskbot-google-token.json`, permission `drive.file`).
- **Back up right now:** `.venv/bin/python folder_backup.py --with-claude-home --force`. **Try it safely:** `--dry-run` lists what would be packed, by area, and uploads nothing.
- **Restore:** download a backup from the Drive folder, then `tar -xzf <file>` creates `Claude/` (the master folder) and `claude-home/` (goes back under `~/.claude`). The same steps sit beside the backups as `HOW-TO-RESTORE.txt` and print with `.venv/bin/python folder_backup.py --restore-help`. Afterwards run `npm install` or rebuild the venv per project, and re-run the three launchd installers.
- **Where failures show up:** `.claude/folder_backup.log`, and an email "Claude folder backup FAILED" in Igor's inbox each time a run fails (Drive unreachable for good, disk under 3 GB free, upload that does not match). A log line "connection trouble ..." is a wait that the run got through, not a failure. Not covered: a job that is not loaded at all, or a Mac that stays off, sends nothing; `bash bots/install_folder_backup.sh --status` shows the newest backup's date.

## Automatic, but not on a schedule

- **Workshop sign-up route:** the Vercel route `frontend/app/api/workshop-signup` wrote each Career Workshop sign-up to a Google Sheet. Nothing calls it since the workshop (2026-09-30).
- **Claude Code stop hook:** `.claude/on-stop.sh` commits and pushes the working tree after every turn and digests the session into the advisor's encrypted memory.

## Adding a bot

Add a row to the table and a short section here in the same shape (does, code, try it safely). Give every new script a `--dry-run`, and say where failures show up.

## Retired

- **Workshop sign-ups sync** (workflow `workshop-signups-sync.yml`, `workshop_signups_sheet.py`): deleted 2026-10-02, the workshop was over. The code is in git history.
- **Positly Reddit finder** (`positly_reddit_recruiter.py`, launchd job `com.positly.reddit-finder`): deleted 2026-10-02, job unloaded and its plist removed.
- **Positly cloud routines** (Saturday performance report, Monday lead import) and the **hourly email responder**: deleted on claude.ai by Igor, 2026-10-02.
- **Monthly wrap-up draft** (cloud routine, 1st of the month: built the CT+ "Monthly Debrief" as a beehiiv draft and emailed Igor): deleted 2026-10-02 at Igor's request, to be revisited later. Its instructions are kept in [unattended-run.md](../.claude/skills/ct-monthly-wrapup/references/unattended-run.md). In testing, everything worked from the cloud (reading beehiiv, duplicating and editing the draft, sending the email) except reading the podcast, YouTube and clearerthinking.org hosts, which the cloud environment's network allow list blocked.

## Unstuck reminder emails
Code: `unstuck/unstuck-suggest-api/api/remind.js`, schedule in that folder's `vercel.json` (`0 13 * * *`, 8 AM New
York in winter). Subscribers come from the bell icon on programs.clearerthinking.org/unstuck (GuidedTrack
"Reminders" item) and confirm by email. The job emails only people who finished at least one round the
previous New York day. Sends through Resend; capped at `REMIND_DAILY_CAP` (95) emails a day for the free
plan. To pause: `npx -y vercel@51 env rm RESEND_API_KEY production` in that folder, then redeploy (the bell
icon hides too). Setup steps and everything else: that folder's README.
