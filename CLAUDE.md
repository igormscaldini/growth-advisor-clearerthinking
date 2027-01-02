# Growth Advisor - Clearer Thinking

Igor's "super advisor" for his growth work at Clearer Thinking: a data layer over GA4, Stripe,
beehiiv, Search Console and Google Ads; a Next.js dashboard; and an AI advisor that emails a
weekly letter, answers replies, and remembers every conversation. Read GOALS.md before any
discussion of goals, targets or priorities: hitting the 2027 goals is Igor's priority (the same file keeps the
2026 targets and how that year ended).

Location (since 2026-12-16): `<master folder>/work/clearer-thinking/growth-advisor` (2026-12-14 to 16 it was
`<master folder>/clearer-thinking/growth-advisor`, before that `Growth Advisor - Clearer Thinking`). Igor starts Claude Code
in the master folder (`~/Documents/Claude`), whose CLAUDE.md maps every project; sibling
paths below are relative to this repo (`../newsletter-ratings`, `../programs-static`, `../published-pages/<name>`). Commands
in this file and in the skills assume this repo is the working directory: `cd` here first. The memory notes cited below
(`project_...`, `reference_...`, `feedback_...`) were copied into the master folder's Claude memory on 2026-12-14. If this folder
ever moves again, four things name its location and all four broke on 2026-12-16: the master folder's hook command
(`.claude/settings.json`) and its skill and agent links (until fixed, no auto-push, no digest, no skills); the Granola job
(re-run `bash bots/install_granola_sync.sh`, the launchd plist stores absolute paths; same for the Notion job and the folder backup job added 2026-12-21,
`bash bots/install_notion_sync.sh` and `bash bots/install_folder_backup.sh`); the absolute path inside every
`.venv/bin` script and `activate` (rewrite it or rebuild the venv; `.venv/bin/python -m ...` keeps working meanwhile); and
`~/.claude/scripts/gh-pages-prototype.sh` (its `BASE_DIR`). `advisor_conversations.find_workspace` finds the master folder by
its hook registration at any depth, and `tests/test_advisor_conversations.py` fails when that hook path is stale.

## Layout
- `bots/README.md`: index of every recurring bot (GitHub Actions, Claude cloud routines) with schedule, code and how to run or pause it. Update it whenever a bot is added,
  changed or retired; the code itself stays in the root and `.github/workflows/`.
- Monthly wrap-up routine: tried 2026-10-02 as a Claude cloud routine (beehiiv draft + review email on the 1st),
  then deleted the same day at Igor's request; he will come back to it. The runbook stays at
  `.claude/skills/ct-monthly-wrapup/references/unattended-run.md`. What blocked it: cloud routines only reach
  allow-listed hosts (podcast.clearerthinking.org, www.youtube.com and www.clearerthinking.org returned 403);
  connectors bypass that list, and with no GitHub connection on claude.ai the run curls the runbook from `main`.
- `data_layer.py`: every metric function (GA4, Stripe, beehiiv, GSC, Ads). Streamlit cache
  decorators are harmless outside Streamlit. `_beehiiv_get` wraps beehiiv calls with
  timeout + retry; route new beehiiv endpoints through it.
- IMPORTANT: GitHub heavily throttles `schedule` events on this repo. Measured 2026-09-09:
  the `*/5` reply cron and the `*/30` snapshot cron BOTH actually fire only ~5-6 times a day
  (gaps of 2-4.5 h), regardless of the interval written. Tightening a cron expression does
  nothing. For anything needing real freshness use `workflow_dispatch` /
  `repository_dispatch` (not throttled) driven by a webhook or an external scheduler.
- `fetch_snapshot.py` -> `frontend/public/snapshot.json` (GitHub Actions cron nominally every
  30 min but see the throttling note above,
  25-minute budget) -> Vercel dashboard at https://growth-advisor-clearerthinking.vercel.app/.
  `frontend/public/beehiiv_new_subs_cache.json` is an incremental cache committed with the
  snapshot; delete it to force a full re-walk (takes ~25 min).
  The 7d/30d/90d presets read `periods` as fetched; Custom, This month and Year to date are rebuilt in the
  browser by `frontend/lib/aggregate.ts` (`buildSlice`) from `daily_window.kpi`, so every series added to
  `fetch_range` must also be sliced there or those three views show 0 (new_stripe_subs and the per-campaign
  unsubscribes did exactly that until 2026-11-13). Verify with `period.current` under "This month", not 30d.
- Flow tab (2026-11-13): first-touch source -> landing page (Home / Articles / Tools / Other) -> outcome (Submitted Email,
  plus_sign_up), unique users. `flow_model.py` is the single source of the page rules: an expression tree compiled into GA4
  dimension filters AND evaluated in Python (`tests/test_flow_model.py` checks both agree), plus the channel -> source map.
  `data_layer.ga4_flow_ranges` (exact users for the 3 presets, one multi-range query set) and `ga4_flow_daily` (daily rows
  for custom ranges) only ask GA4 for date x firstUserDefaultChannelGroup reports: on 2026-11-13 every report that RETURNED
  `landingPage` timed out (504/429/502) while trivial queries passed, so pages live in filters only. Frontend: `lib/flow.ts`
  (graph builder, `lib/flow.test.ts`), `components/flow-tab.tsx` (d3-sankey, labels dodged with leader lines, table view,
  no-outcome band off by default). Cognitive and PDF sales are Stripe-only boxes because GA4 purchases arrive "(not set)".
  Reviewed mockup + its builder: `reports/flow_tab_mockup_2026-11-13_src/` (build.py renders from data.json or data_interim.json).
- MLA = MailList Accelerator: CT brands a copy of a tool for a partner org (e.g. `/p/hive/worlds-biggest-problems-quiz`,
  the main quiz program 20481 fed a `brand_data` variable), runs ads under the partner's name and sells the subscribers at a
  $3-15 CPA; opt-ins are stamped in beehiiv's `MLA Tags` custom field. The Hive pilot (2026) is dissected in the memory note
  `project_hive_mla_pilot`: most delivered subscribers were existing CT readers, so never quote it as paid acquisition.
- Monetization table (dashboard `#monetization`; reworked 2026-12-29): Stripe lines for the selected period plus manual lines
  that are absolute totals. `MANUAL_REVENUE` in `fetch_snapshot.py` is the single source of the 2026 manual lines and `MANUAL_REVENUE_2027` of this year's
  (empty on Jan 1; `dashboard.py` and `weekly_advisor.py` import them). The Monetization table still adds 2026's lines to any
  period (`frontend/lib/revenue.ts`); the goals table counts the goal year only (see the goals entry below). To publish
  an edit without waiting for the throttled cron, rewrite `snapshot.json`'s `manual_revenue` with `manual_revenue_block()`.
  A sponsor or affiliate partner paying through Stripe must also go in `data_layer.MANUAL_REVENUE_CHARGE_IDS` (charge id), which
  every Stripe revenue metric skips, or the money is counted twice: Non-Trivial's $1,500 and Reconstellation's $500 were until that
  day. Stripe categories (`_charge_bucket`, one loop `_bucketed_charges`): subscriptions, pdf, cognitive, `tips`, other. A tip is
  told by its payment intent (the paid Checkout Sessions of `TIP_JAR_PAYMENT_LINK`), never by amount. The "Other" tooltip reads
  `daily_window.other_revenue` (`stripe_other_revenue_daily`; `otherRevenueBreakdown` slices it for any range): each charge is
  named by its Checkout Session's product through `OTHER_REVENUE_LABELS`, FIXED labels only, because a product name can hold
  personal data (one payment link is named with a customer's email address) and the snapshot is public. A new product needs an
  entry there or it shows under the unnamed label; a "Sponsor or affiliate payment" line in the tooltip is a charge to add to
  `MANUAL_REVENUE_CHARGE_IDS`. How the manual lines were filled that day (Igor's rules): Content Sponsorships = flat fees + each
  CPM deal's rate x beehiiv TOTAL opens of its sponsored editions ("we'll consider impressions as total opens"), capped per deal;
  the rates and caps live in the Gmail threads with each sponsor and are kept out of this public repo (memory note
  `project_sponsorship_outreach_2026_10` has the post ids and where to look). It is an estimate until the invoices go out
  (80,000 Hours first week of January 2027, GWWC around Feb 1), so refresh it then. Beehiiv Ad Network = beehiiv's own ledger
  (connector `list_ad_reports`, cross-checked with `get_earnings`): that money never reaches CT's Stripe account, beehiiv pays it
  through a Stripe Express account under its own platform. Affiliates holds Overcome's course commissions at Igor's figure
  (6 x EUR 600), which the emails did not confirm on 2026-12-29.
- `weekly_advisor.py`: Friday 11:00 UTC letter (results, the week's work, next week's
  priorities), filed in the inbox as unread. With no letter (Claude call failed) the email is
  "NO LETTER, numbers only" (reason + fix on top, raw numbers below) and the run exits 1; a
  failed data source alone is only "PARTIAL" and stays green. `--preflight` (same workflow,
  Wednesdays, or `gh workflow run weekly-advisor-email.yml -f preflight=true`) tests every
  credential the letter needs and emails only on failure. `advisor_reply.py`: answers Igor's replies with live data tools every 5 min
  (headless Claude Code whose only tool is Bash, allow-listed to
  `advisor_reply.py --tool <name> '<json>'`). Routine mode (`--brief` then `--send-letter`,
  see `bots/ADVISOR_ROUTINE.md`) is an optional alternative scheduler, not the default.
  `advisor_inbox.py`: Gmail scan of the week's threads. `advisor_conversations.py`: digests
  Claude Code transcripts. `advisor_memory.py`: the encrypted memory store all of them share.
- Weekly read (2026-12-22; `weekly_reading.py`, `weekly-reading-email.yml`, Mondays 08:00 UTC; README has the full entry): one
  reading suggestion, a reflection for Igor's work, a radar of the week. He asked for it DAILY on 2026-12-21 and as "the weekly
  email with reading and reflections" on 2026-12-22; the cadence is only the cron line. Three headless calls, and the split is the
  safety design, keep it: PLAN (no tools, private context) -> at most 10 short search angles (capped in `parse_angles`); RESEARCH
  (WebSearch + WebFetch only, public material only: `ROLE`, GOALS.md, angles, links already sent) -> dossier; WRITE (no tools,
  private context + dossier). Never give the web session his notes, and never give a session that holds them a web tool. In code,
  not in the prompt: minimum 6 searches and 4 opened pages or no edition; footer counts and the link check come from the stream's
  tool record (`research_record`, `check_links`; a fetch that answered with a bot check is not an opened page, `hit_a_wall`); em dashes stripped; editions logged encrypted in `advisor_memory/reading/` and
  pushed. Goal figures come from the committed `frontend/public/snapshot.json`, so the job has no data credentials. Nothing private
  may be printed there on CI (public logs): `say()` lines are counts only, and `--dry-run` prints the text only off CI. Replies to
  an edition go through `advisor_reply.py` (`READING_SUBJECT`, and only in a thread that holds an edition: `thread_has_edition`),
  whose `remember_this` is how his feedback reaches the next editions. CLI facts verified 2026-12-22 (2.1.x): `--setting-sources ""
  --strict-mcp-config --tools "WebSearch,WebFetch" --allowedTools WebSearch WebFetch` gives a headless session exactly those two
  tools; WebFetch returns a small model's answer about the page, not the page text, so "opened" is the honest word, not "read".
  Learned from the first runs (2026-12-22): the writer compared a 28-day figure with a 30-day one and read GA4 users as visitors
  (they counted opened emails then, fixed at the source the same day), hence `MISLEADING` and `HOW_TO_READ` in `goal_figures`; on GitHub (whose `ADVISOR_MODEL` is not the Mac's) it ignored its word
  limit twice (781 and 765 words), so `shorten` sends an edition over `MAX_WORDS` back once to be cut, from the draft alone, and
  keeps the draft when the cut is unusable; the research renamed a metric, hence the "page's own name and definition" rule. To test a
  prompt change cheaply, re-run only `write_edition` on a saved dossier (one call) instead of the whole pipeline. To check a
  page that blocks fetchers (PubMed Central does), open it in Chrome: its bot check redirects by itself after a few seconds.
- Task bot (2026-11-18; guide, setup and limits in `bots/TASK_BOT.md`): Igor forwards an email to his `+claude` Gmail address with an
  instruction on top and `task_bot.py` carries it out through headless Claude Code whose only tool is `task_bot.py --tool <name> '<json>'`
  (the shared bridge is `tool_bridge.py`, also used by `advisor_reply.py`). The catalogue and EVERY safety limit live in `task_actions.py`,
  in code, not in the prompt: actions only on addresses that appear in Igor's email, per-email budgets, Stripe cancel at period end only,
  refunds up to the unrefunded amount of that person's charge (no other cap, Igor 2026-11-20), and emails only as Gmail DRAFTS.
  CONFIRM FIRST since 2026-11-20 (Igor): a new task is read-only; the model proposes changes (`propose_changes`, validated live) and the
  reply opens with "What I understood" + the numbered plan; the plan rides in the `X-CT-TaskBot-Plan` header (trusted only with the SENT
  label); a plain "yes" (rule-based `reply_kind`, never the model) makes `execute_plan` call the gated tools with exactly those arguments;
  "no" cancels, anything else re-plans, 7-day expiry. Keyword shortcuts (2026-11-29; first word of the instruction): `churn` = fixed recipe
  through the same yes (Angel draft only for Navigators, her address built in as `OVERCOME_CONTACT`), `beehiiv`/`behiiv` = unsubscribe the forwarded
  sender at once, in code, no model and no yes (Igor's choice). Questions about CT are answered with advisor_reply's read-only tools + memory
  (`READ_ONLY_TOOLS`, `advisor_background`). Google Docs/Sheets/Slides (2026-11-22, `task_google.py`): CREATE only, into a Drive folder "Claude tasks", never
  shared, no yes needed; own token `TASKBOT_GOOGLE_TOKEN_JSON` (drive.file, `auth_taskbot_google.py --github`). drive.file is per OAuth
  client, so that token can also reach sheets other scripts made with the same client: never add a list/read/edit/share tool. The log is also the dashboard's Tasks tab (`#tasks`, `/api/tasks`, same password; cookie
  path is `/`). Stripe gotcha: a refund on a made-up charge id returns 404 BEFORE the permission check, so the key probe refunds more
  than the latest charge (always rejected: 400 with permission, 403 without). Authentication = the message carries
  Gmail's SENT label and is addressed To the +claude address; anything else is never a task. The bot labels a task "Claude tasks" BEFORE
  acting (at most once), replies in the thread To the +claude address (so Igor's Reply comes back as a follow-up) with an `X-CT-TaskBot`
  header, and builds the report from the tools' own record. Log = private Google Sheet "Claude tasks" (`task_log.py`, `TASK_LOG_SHEET_ID`
  in `.env`, GitHub and Vercel; its Contacts tab is who drafts may also go to, edited by Igor), shown by the password-protected page
  `frontend/app/tasks` (`TASKS_PAGE_PASSWORD` in Vercel; `lib/tasks.ts` uses node:crypto, so client components import its types only).
  Runs from `task-bot.yml`: started within a minute by `frontend/app/api/task-bot-ping` (Vercel Cron every minute, `frontend/vercel.json`;
  the team is on Vercel Pro; asks Gmail for untaken task mail and dispatches the workflow with `TASK_BOT_GITHUB_TOKEN`, guarded by
  `CRON_SECRET`; decision rules in `lib/task-ping.ts`), with the throttled cron as fallback. NEVER print names, addresses or email text there (public logs). Cancelling needs `STRIPE_TASKBOT_KEY`
  (restricted key with Subscriptions: write; the shared Stripe key is read-only, a write gets 403); `bash bots/set_task_bot_secrets.sh`
  sets it, the page password and the GitHub token (three hidden prompts, each tested before saving). Verified live while building: mail sent to the +claude alias IS delivered to the inbox as unread
  (unlike mail to the plain address); `messages.insert` fakes a received email for tests; stripe-python 15 objects are not dicts (use
  `.to_dict()`) and `current_period_end` sits on the subscription ITEMS; beehiiv unsubscribe is `PUT /subscriptions/{id}` with
  `{"unsubscribe": true}` (status becomes `inactive`; the existing key can write); the Vercel CLI works as `npx vercel` in `frontend/`
  (`printf value | npx vercel env add NAME production`).
- Task runner on the Mac (2026-12-20; guide in `bots/TASK_BOT.md`, "Tasks for your Mac"): the email task bot's second half, for tasks about ANY project in
  the master folder. Igor's three decisions that day: a Mac runner beside the cloud bot (not a replacement); local work free, everything that leaves the Mac
  on his yes; an email carrying other people's text runs read-only until his yes. Hand-over: the cloud bot stays first reader and labels the email
  "Claude tasks/For Mac" (`task_bot.mac_route`: first word `mac`, or a follow-up in a thread whose latest bot reply has header value `handoff`/`mac`/`mac-plan`,
  both by rule; or the model's `hand_to_mac` tool), all behind the repo VARIABLE `TASK_MAC_ENABLED` (set by `bots/install_task_mac.sh`, unset = the cloud bot is
  unchanged). `task_mac.py` (launchd `com.clearerthinking.task-mac`, every minute) runs `claude -p --permission-mode dontAsk` in the master folder, one email
  thread = one Claude Code session (`--session-id`, then `--resume`), state in `<master>/.claude/task-mac/`. `task_mac_guard.py` is a PreToolUse hook that
  decides every tool call by phase (`locked`, `normal`, `approved`, plus `tainted` once a run read the inbox); never in any phase: sending email, browser or
  desktop control, secret files, sudo, the runner's own files. The final message's `NEEDS YOUR YES:` / `FILES:` / `STATUS:` blocks become the plan, the
  attachments and the status. Its sessions set `CT_TASK_MAC=1`, which makes `on-stop.sh` exit at once (no auto-push, no digest). Claude Code facts verified
  live while building (CLI 2.1.322): a hook that CRASHES does not fail closed in dontAsk mode (the command still ran), so the guard answers deny on any error
  and each run also gets static `permissions.deny` rules; `--tools` is IGNORED on `--resume` (Bash stayed), while denying whole tools in `--settings` does
  remove them on a resumed session; `--strict-mcp-config` with no config drops every connector for that run; `Read(**/.env)` deny rules also stop `cat .env`
  in Bash. The guard recognises outward commands by NAME only (`OUTWARD_BASH`, `KNOWN_CHANGERS`, change flags): add a new account-changing script to
  `KNOWN_CHANGERS`. Test without the cloud bot: `messages.insert` a task with labels SENT + "Claude tasks" + "Claude tasks/For Mac", then `python task_mac.py`.
  macOS permissions (measured 2026-12-20, macOS 15.3; the first installed run hung on this): the job's program is the launcher `ClaudeEmailTasks`
  (`bots/task_mac_launcher.c`, built by the installer into the state folder), NOT Apple's Python.app as in the Granola job. Under a launchd job whose program is an
  Apple binary, every non-Apple program it starts (Claude Code, Homebrew python) becomes its own "responsible process" for TCC, while Apple's tools inherit; under a
  non-Apple parent everything inherits (check with `responsibility_get_pid_responsible_for_pid` through ctypes). TCC knows Claude Code by its versioned path
  (`~/.local/share/claude/versions/<v>`), so it would prompt for Documents again after each update, and a prompted process just blocks (in `getcwd`, 0 CPU) until
  someone clicks. With the launcher, the folder permissions (Documents, Downloads; no Full Disk Access) belong to one fixed path; a rebuilt launcher is a new
  program to TCC. TCC prompts queue: an unanswered dialog holds up the next one. An install whose first run is still paused on a question after 3 minutes
  stays installed with the hand-over off and a note (`switch-on-when-ready`) in the state folder: the first run that gets through switches the variable on
  itself (`task_mac.switch_on_if_asked`, through `gh`) and emails Igor. State on 2026-12-20: installed and paused that way, his two clicks outstanding.
- Granola meeting notes (2026-11-23): `granola_sync.py` runs on Igor's MAC (launchd, `bots/install_granola_sync.sh`; README has
  why and how), headless Claude Code with only the claude.ai Granola connector -> encrypted `advisor_memory/meetings/`. Read by
  the letter (`gather_mac_copy`, stale after 3 days -> PARTIAL + preflight) and the `meeting_notes` tool (reply + task bot).
  CLI gotchas verified that day: `--setting-sources ""` WITH `--tools ""` loads zero tools, and `--system-prompt` also hid the
  connector; a tool-less model answers `[]`, so the sync requires a search_meetings call in the stream-json. Free plan = 30 days.
  Working since 2026-11-26 (first sync ever; a manual `.venv/bin/python granola_sync.py` from Terminal or Claude Code also clears
  the preflight for 3 days). Two things were wrong: the job was not loaded (no reboot since install; check `launchctl print
  gui/$(id -u)/com.clearerthinking.granola-sync`), and macOS (TCC) refused it `~/Documents` with `Operation not permitted`. TCC
  judges a launchd job by the program launchd STARTS: the venv's python is Apple's launcher `bin/python3.9`, identified by path,
  never prompted for (Apple platform binary), and NOT covered by Full Disk Access given to Python.app. Fix = Igor granted Python.app
  Full Disk Access and the plist starts `Python.app/Contents/MacOS/Python` with `__PYVENV_LAUNCHER__=<venv python>`. Diagnose with
  `/usr/bin/log show --last 1m --info --predicate 'subsystem == "com.apple.TCC"'` (plain `log` is a zsh builtin).
- Claude folder backup (2026-12-21, Igor: "a routine that backup my Claude folder every day into my Google Drive"): `folder_backup.py` runs on Igor's MAC (launchd 11:00 and 16:00, the first run of the day makes the backup; `bots/install_folder_backup.sh`, a reinstall keeps the installed mode; README has the exclusions, the retention rule and the restore steps). One `.tar.gz` of the whole master folder plus `claude-home/` (parts of `~/.claude`: global CLAUDE.md, settings, skills, scripts, this folder's memory notes) goes to the Drive folder "Claude folder backups" through the task bot's drive.file token, is checked against Drive's size and MD5, then old copies are trashed (30 daily + 12 monthly kept). Igor's two choices that day: NOT encrypted (the `--encrypt` path with a Keychain passphrase exists and is tested, unused) and Claude Code's own files included. It lists and trashes Drive files, which `task_google.py` must never offer the bot: here no model is involved and both are limited to its own folder and backup-named files. Shared pieces born with it: `local_ipv4.py` (the IPv4-only lookup, also used by `task_mac.py`) and `bots/launchd_python_job.sh` (plist and Python.app logic of the Granola, Notion and backup installers). A failed run emails Igor; a job that is not loaded or a Mac that stays off alerts nobody. Sleep (fixed 2026-12-26, after two "Broken pipe" emails and a silent day on Dec 23): launchd starts a missed run inside a sleeping Mac's background wake (Dark Wake: about 45 s every 15 min on mains power, 2 s on battery, often with no network), and `caffeinate -i` "has no effect if the system is in Dark Wake" (Apple's IOPMLib.h), so the Mac went back to sleep mid-upload. Now the run uses `caffeinate -i -s` (`-s` holds that wake, mains power only) and `patiently` around every Drive call (waits out connection trouble, gives up after 10 failures in a row with no byte gained). Library facts behind it: googleapiclient's `next_chunk(num_retries=N)` retries only Google's 5xx and 429 answers, a dead connection raises out of it, and the NEXT call resumes by asking Drive how much it has; httplib2 keeps the dead connection unless it is closed. `tests/test_folder_backup.py` runs the real library against a fake upload server (`FakeUploadServer`); the same was checked once against the real Drive by shutting the live socket twice. Any other launchd job here that must finish a long network task has the same exposure. Diagnose with `pmset -g log | grep -E ' (Sleep|Wake|DarkWake)  '` against the log's times.
- Notion copy for the letter (2026-12-21, Igor: "have the weekly email also check my Notion"): `notion_sync.py` runs on Igor's MAC
  (launchd 07:45 and 19:45, `bots/install_notion_sync.sh`; README has what and why) -> ONE encrypted snapshot
  `advisor_memory/notion/snapshot.md.enc`, read by the letter only (`MAC_COPIES` in `weekly_advisor.py`: same 3-day staleness rule
  as the meetings; no reply-bot tool yet). It copies every top-level page of his Private section whole (his planner: Brain Dump,
  a page per weekday, For Next Week; personal errands included, the letter is told to skip them) plus the titles of the team
  Docs pages edited in 7 days. TWO WORKSPACES since that evening (`WORKSPACES`): the planner lives in "Personal", the Docs in
  "Clearer Thinking Notion". One Notion login covers one workspace, so there is one user-level Claude Code entry per workspace
  on the same URL (`notion-personal`, `notion`; `--add-logins` creates a missing one, signing in is Igor's, by hand); each run
  checks with `notion-get-self` that the login is in the expected workspace, and the snapshot is all or nothing. One headless
  session per workspace, each a COURIER: it gets that Notion entry alone and five read
  tools, makes a fixed list of calls, and the script reads the pages from the tool results in the stream-json
  (`advisor_memory.stream_tool_calls`), refusing a run that skipped a listed page. CLI facts verified that day (2.1.322 and
  2.1.353): `--strict-mcp-config --mcp-config '{"mcpServers":{"notion":{...}}}'` reuses the login of the user-level server of
  the same name and URL, and with it `--tools ""` removes every built-in tool while the server's 64 tools stay (unlike a
  claude.ai connector, where that combination loads nothing); a tool result arrives in a `user` event as a string or a list of
  text blocks. The team's workspace is not on Notion's Business plan: search cannot filter or sort by edit date, so recent
  edits come from a date filter on a named database. The session helpers Granola and Notion share (`connector_command`,
  `run_connector_session`, `tools_called`, `sync_stamp_due`) live in `advisor_memory.py`.
- Google Ads agent (built 2026-12-22, full autonomy since 2026-12-24; `bots/README.md` has the full entry): `ads_agent.py` on `ads-agent.yml` (twice a day; weekly cycle on the first run of a Monday; creative step every 28 days), LIVE while the repo variable `ADS_AGENT_LIVE` is 1. Igor's words: "a fully AI automated agent that manage Clearer Thinking Google Ads... our goal is to generate newsletter subscribers who will open our emails" (Dec 22), then "Apply all changes you judge necessary, including creative assets... you can also change the URL UTMs... without my approval. The only two hard rules are: limit spend for 50/day; always let me know by email what changes were made, and why" (Dec 24). So it never asks: it acts and reports, and a new kind of decision should become a rule with limits, not a question. Keep the split: numbers decide in `ads_rules.py` (pure), every limit is in `ads_actions.py` (eight kinds of change, each undoable, logged with reason and evidence in the encrypted `advisor_memory/ads/ledger.json.enc`), the model has no tools and only proposes language judgements, and `ads_config.py` is the one file Igor edits. The two hard rules in code: `TOTAL_DAILY_BUDGET_CAP` = 50 counts EVERY enabled campaign of the account (`cap_guard` cuts the managed budgets the same run if someone enables another one; `tests/test_ads_agent.py` fails if the cap is raised; it caps budgets, and Google may spend 2x a budget on one day); each applied change carries `reported: False` until an email named it, a failed email ends the run red and the next email lists the change (`unreported`, `cmd_run`). The objective is `ads_cohorts.evaluate`: open rate of the campaign's beehiiv cohort over the organic tool sign-ups' rate standardised by sign-up day (a pooled comparison is biased, `tests/test_ads_cohorts.py` shows it), bootstrap interval over subscribers, FAILING only when the whole interval is under 0.5; "cost per reader" = spend / (new subscribers x open rate). Countries are now the agent's: `countries` (the eight proven ones) is applied once, `candidate_countries` go on test two at a time while the campaign passes, and each country is kept or dropped on its own subscribers (`restrict_plan`, `country_plan`, `ads_cohorts.country_readings`; a country change needs the failing verdict AND the independent `simple_check` to agree, `confirmed_failing`, because a dropped country is never re-added by the agent); never a country from outside the two lists, never an empty list. That needs the country per subscriber, and beehiiv stores none and only three UTM fields, so since Dec 24 the asset group's final URL carries `utm_campaign=<tag>__{loc_physical_ms}__{device}__{assetgroupid}` (`A.tracking_tag`, read by `ads_cohorts.parse_tag`; base tag = the part before the first `__`, so old and new sign-ups count together; `tag_watch` puts the old URL back if sign-ups stop reaching the list within ten days). Why it works: the tool forwards `utm_source`, `utm_medium` and `utm_campaign` verbatim (GT subprogram "MailChimp - Subscribe - quick emailed report", seen in the Rationality test's compiled run), and the test only branches on `utm_medium = "cpc"`. Google facts behind it (help answer 6305348, read Dec 24): Performance Max fills `{loc_physical_ms}`, `{loc_interest_ms}`, `{device}`, `{assetgroupid}`, `{campaignid}`; `{network}`, `{placement}`, `{creative}` are not offered there; with parallel tracking a tracking template never reaches the page, so the tag has to sit in the final URL. Changing an asset group's final URL puts the whole asset group into review (`PENDING`, `ASSET_GROUP_UNDER_REVIEW`, seen Dec 24), hence one tag change per 90 days. `beehiiv_walk.py` is the shared forged-cursor walk (37 days of sign-ups with stats in under 2 minutes at 6-hour segments; it forces IPv4). State on 2026-12-24: change 1 put the eight countries back on `[PMAX] Rationality Test` (the only enabled campaign, $50 a day), change 2 completed the tag; readings restart with sign-ups from Dec 25 (`regime_start`), a campaign verdict needs about three weeks, countries about five. Facts found building it: (1) on 2026-11-29 at 15:20-15:22 UTC, in one sitting under Igor's login, the "[Drip Campaign] New Subscribers" automation was switched off (state `finishing`) AND all eight country targets were removed in the Google Ads UI; the campaign ran worldwide until Dec 24 (India 60% of spend, YouTube 63%, placements were Indian school exam-prep videos). (2) Measured 2026-12-22: the 8-country cohort (sign-ups Oct 28 to Nov 28) cost $2.95 per new subscriber and opened at 94% of the organic rate (range 81 to 107%), $11.67 per reader; the worldwide cohort (Nov 30 to Dec 15) cost $0.64 and opened at 17% (range 6 to 30%; 8 opens on 179 emails, 171 people), $14.31 per reader. That reading is first emails only, which run low (the core cohort read 0.74 on its first emails in Nov and 0.94 once settled; the spring 2026 worldwide cohort settled at 0.42), so a worldwide reader costs somewhere between about $5.60 and $14. Say both halves whenever this comes up. (3) Regular posts go to the segment "CT Audience - All Subscribers", whose rule requires `signup_date <= NOW() - 1 week`, so with the drip off a new subscriber gets NOTHING for at least 7 days: on Dec 22 nobody who signed up since Dec 4 had received any email. So per-subscriber `total_received` is 0 for recent cohorts and a quality reading needs sign-ups 2 to 3 weeks old; the drip is a beehiiv setting only Igor can switch back on, and it is still off. (4) One Google Ads client per process (`ads_data._CLIENT`): each new client costs ~77 s here; `ads_data.rows()` returns nested dicts with enum names, not protobuf objects. (5) PMax per-asset conversions per impression vary 100x between assets because assets serve on different networks, so `weakest_assets` needs a wide margin and at least 10 expected sign-ups, it only reads assets from the current country set-up on, and the creative step is held until that set-up is 14 days old. (6) The campaign bids on the whole PURCHASE/WEBSITE goal category, seven primary actions, but Submitted Email is 90 to 92% of its conversions (Oct 28 to Dec 23), so the bidding signal was left alone. (7) Not done, each needs Igor's explicit yes: uploading subscriber-level data to Google (Customer Match, or `{gclid}` plus an "engaged subscriber" offline conversion, which would let Google bid on openers).
- `inbox_drafter.py` (2026-11-29; PAUSED 2026-12-06 by Igor, workflow disabled; `bots/README.md` has the rules): 6 AM Sao Paulo (Vercel Cron `inbox-drafts-ping` -> `inbox-drafts.yml`) reply DRAFTS
  for new mail from people, never sends, no summary email (Igor). Dedupe = hidden label "Claude drafts/Checked" set before the model runs.
  Igor's email voice for all bot drafts lives in `task_actions.DRAFT_VOICE`. Locally, Python Google calls hang on this Mac's broken IPv6
  route (curl is fine): force IPv4 (filter `socket.getaddrinfo` to AF_INET) for one-off local runs.
- `accountability_pairs.py` (accountability partners of the Nov 24 procrastination workshop; steps, hold rules and how to try it are in `bots/README.md`): one intro a month, a new partner each time, rounds in `ROUNDS`. Dec 1 was sent (89 intros). Jan 4 (Igor, 2026-12-26: "Draft all emails in my Gmail", then "schedule all of them to Jan 4, 12pm eastern time"): 90 pairs in the sheet tab "Jan 4 (to send)", one Gmail draft each under the label "Accountability intros (Jan 4)". SENT EARLY on 2027-01-02 on his word ("Send the emails today, instead of Jan 4"): 90 intros, 0 failed, from his Mac with `send --round "Jan 4" --now` behind `local_ipv4.force_ipv4()`, because the workflow passes `--now` only to a dry run, so a real send before a round's time cannot be dispatched. The Jan 4 crons (`accountability-pairs.yml`, started by the Vercel Cron route `accountability-ping`) still fire and find every row sent. Gmail's own "Schedule send" cannot be set through the API, which is why a round's drafts stay under Drafts until its send. The sheet's "Not paired" tab is the one list of people never to pair; put every removal there with its reason. Before preparing a round, read the replies to the previous intros in Gmail: a "stop" is not picked up automatically (the one of Dec 2 sat unnoticed until Dec 26). TRAP: the "Undelivered Mail Returned to Sender" notices that reach Igor after a round are his Gmail auto-reply bouncing off the forwarding address (`SRS0=...@clearerthinking.org`, one per person who replied to him), NOT participants' addresses failing; he read them as invalid addresses on Dec 26, and none of the 89 December intros had bounced. A real bounce would come back the same way (the alias sends through mail.hover.com) and name the participant's own address. Also on "Not paired", confirmed by Igor on 2026-12-26 ("keep them out"): two possible minors (held in December) and one man who withdrew on Dec 1 for a family emergency; they stay out of later rounds too unless he says otherwise (my reading: his answer was about January). A February round is NOT set up: it needs a `ROUNDS` entry (provisional tab "Feb 1", after "Dec 1" and "Jan 4"), its text file, cron lines in the workflow and in `frontend/vercel.json`. With two sessions open in this repo, the other session's Stop hook commits and pushes your half-done files (`git add -A`), so personal data stays in the scratchpad at every moment.
- `stripe_navigator_subscribers.py`: Navigator subscribers -> Google Sheet, synced every
  15 min (`navigator-sheet-sync.yml`, sheet id in the `NAVIGATOR_SHEET_ID` secret and
  `.env`). The sheet write is an UPSERT matched on Subscription ID: columns right of the
  owned ones belong to Igor and are never touched. `--rebuild` is the destructive path and
  the cron never passes it. `--sheets` errors without a target rather than creating a stray
  sheet; pass `--new-sheet` to create one deliberately.
- Newsletter ratings dashboard is a SEPARATE project: `../newsletter-ratings` (private repo
  igormscaldini/ct-newsletter-ratings, Vercel project ct-newsletter-ratings on Spark Wave, public page, env in its
  `.env.local`). It pulls GT program 38551's CSV export + beehiiv; its README has the counting rules. Email link
  scanners click all 5 rating links right after each send; Igor chose (2026-09-29) to count every run anyway, no filter. Also sends a
  Monday 12:00 (São Paulo) email to Igor, Travis and Spencer (since 2026-11-23; `REPORT_RECIPIENTS` in its `lib/job.ts`) via
  Vercel cron + Gmail API (its README has the details). Each row merges every send of one article (by the rating links'
  `article` URL); re-sends to non-openers pull the merged open rate down.
  A feedback box shipped with its `ARTICLE_URL` placeholder unreplaced sends that literal to GT: `PLACEHOLDER_WINDOWS` in
  its `lib/ratings.ts` maps such runs to the article by start date (first entry: the steelman article, Oct 22-28, 2026);
  placeholder runs outside every window are dropped, so add an entry (and push main) whenever it happens again.
- Members-only newsletter gate: `guidedtrack/Members-Only Content.gt` (GT 38912, embedded at
  programs.clearerthinking.org/members-only-content/) + `frontend/app/api/member-check/route.ts`. A reader
  is let into the full version (GT 38913, keyed) when beehiiv's `h={{subscriber_email_hash}}` link param OR an
  email typed on the pitch page (`&ask=1` opens that form first; used by the web paywall box) matches an active
  or past_due Stripe subscription. Templates are filled and pushed with `members_only_programs.py`
  (docstring has the push commands); `gt pull` + diff first. Snippets in `newsletter_snippets/`.
- CT+ coaching hand-off (audited 2026-10-28): the perks dashboard (programs.clearerthinking.org/dashboard.html, GT kio8ir3,
  card text in the subprogram "CT Perks - cards", GT 34374 `vj43l7g`, which IS listed in Igor's GT account as of 2026-11-18) sends Navigators from a "Find Your Coach" button to
  Overcome's own form https://signup.overcome.org.uk/clearerthinking; the GT "Coaching Matching Form" (32851) is retired. Welcome
  series = beehiiv automation aut_fd6df732 (welcome + coaching testimonials + tier-specific check-ins). Memory note
  `project_navigator_coach_matching_wording` has the full touchpoint map; no CT copy says "choose", the button and the
  /coaching "Request Your Coach" heading are what imply it.
- `stripe_cancellations_report.py`: separate scheduled email. `seo_advisor.py`: monthly SEO email,
  schedule removed Sep 2026 at Igor's request (manual `workflow_dispatch` only).
- `site_health_check.py` (`site-health-check.yml`, daily): sends Igor ONE "Website Checks - <date>" email
  every day listing each check and its status (his choice 2026-10-02: no alert-only mode, no weekly
  summary, never two emails). Six checks: GA4 key events site-wide and per tool, menu pages,
  Sign Up links on /plus and /coaching, Stripe checkout (headless Chrome), beehiiv API subscribers. Rules,
  thresholds and their backtest are in the file header. It exits non-zero only when the email could not be
  sent (a failed run triggers GitHub's own email). The checkout check creates 3 REAL runs a day of GT program
  34235 (+ unpaid Stripe sessions), tagged `src=healthcheck` / `igormscaldini+healthcheck@gmail.com`:
  exclude them whenever that program's runs are counted as sign-up clicks.
- `seo_hub_pages.py`: builds the /all-articles + /all-tools link hubs into `~/Downloads` (paste into a
  NATIVE Wix text element; a Wix HTML embed is an iframe, so its links would not count). Re-runs only
  fetch titles missing from the committed cache.
- `wix_publish_hub.py`: publishes that articles hub as a Wix BLOG POST (post bodies are server-rendered,
  unlike the /blog gallery). Live since 2026-09-30 at /post/all-clearer-thinking-articles, backdated to
  2026-01-01 so it stays out of the recent feed; 626 links in raw HTML on 2026-11-18, matching the sitemap.
  Rerun after publishing new articles. Needs `WIX_API_KEY` (Blog scope) + `WIX_SITE_ID` in `.env`.
  An API key has no member identity, so `memberId` is REQUIRED or you get "Missing post owner
  information"; it defaults to Igor's member and sets the public byline. `--sync` (weekly cron
  `wix-hub-sync.yml`) diffs the sitemap against the live post, PATCHes + republishes only when
  something changed, and emails Igor either way; it PATCHes richContent/excerpt only, so the
  backdate, byline and slug survive. `reports/seo_hub_titles_cache.json` is COMMITTED (not
  ignored) so CI starts warm; the workflow commits it back.
  Any live blog post can be edited the same way: `GET /posts/slugs/<slug>` to find it (`draft-posts/query`
  cannot filter on slug), PATCH `richContent` on `/draft-posts/<id>`, then publish (done 2026-10-15 for
  /post/guest-posting; Ricos node JSON is in that post's API response). Draft posts carry `hasUnpublishedChanges`:
  check it before publishing or you push a teammate's pending edits. After a publish the plain post URL keeps serving
  the cached old HTML for a while; verify with a `?cb=<random>` query. 2026-10-21: personality.html -> personality-test.html
  in 15 posts (22 links).
- `tools_redirect_map.py` + `tools_redirects.py`: the Wix "Tools" CMS collection (internal id
  `Courses`) auto-creates a /tools/<slug> dynamic page per tool that duplicates the real
  programs.* tool. 85 of them were 301'd to the official pages on 2026-09-30 (ids in
  `reports/wix_tools_redirects_created.json`; `--rollback` undoes exactly those).
  IMPORTANT Wix limits found doing this: the Redirects API DECODES the `from` path before storing,
  so `%3A` becomes `:` and `%3F` becomes `?` and truncates: the 11 slugs with punctuation cannot be
  redirected at all (they earn 0 clicks, so it does not matter). A new redirect also takes up to a
  minute to reach the edge, and a burst of requests gets 429s whose 200 responses are then CACHED,
  which produces convincing false negatives when verifying; throttle and re-check before believing a
  failure. Redirects override live pages and survive page deletion, so no page deletion is needed.
- `reports/blog_discoverability_followup_2026-11-18_src/`: re-test of Markus's 2026-07-30 email on blog discoverability (memory note
  `project_seo_indexing_plan` has the results). Run in order: `crawl_site.py` (every sitemap URL as Googlebot, raw-HTML link graph,
  ~20 min) -> `fetch_wix.py` -> `fetch_gsc.py` (URL Inspection for every post + the Aug sheet, weekly page data) -> `analysis.py`
  -> `cross_check.py` -> `build_report.py`. Result: 574 of 626 articles indexed; the hub, not the Sep 2 sitemap work, did it; 448
  articles still have the hub as their only internal link. Reusable facts: URL Inspection runs ~40 URLs/min on 4 threads (one client
  per thread) and its verdict lags Search Analytics (5 "not indexed" posts had impressions); a Wix category page server-renders only
  its first 20 posts; `GET /blog/v3/posts?fieldsets=RICH_CONTENT` returns all 632 bodies in ~20 s, the fast way to build a link graph.
  `redirect_duplicates.py` there 301'd the 9 duplicated glossary posts (`/post/<slug>-1`) to their originals on 2026-11-19 (ledger
  `reports/wix_duplicate_post_redirects_created.json`, `--rollback` undoes them); the copies are still published in Wix, so
  `wix_publish_hub.listable` now drops any sitemap post whose path is a Wix redirect `from` (hub = 617 links since then).
- `related_posts.py` (2026-11-19): article-to-article links through Wix Blog's own Related Posts (`relatedPostIds`, three per post,
  shown server-rendered in the strip under every article, which otherwise lists the three NEWEST posts under the heading "Recent
  Posts"). `--plan` scores every pair (title + summary + headings blended with full text, TF-IDF) and spreads links (max 5 inbound,
  floor 0.10) into `reports/related_posts_plan.json`; `--preview` renders it; `--apply [--only <slug>]` PATCHes + publishes;
  `--rollback` restores from `reports/related_posts_applied.json`. STATE: rolled out 2026-11-20 to 484 posts (5 had no match above the floor);
  Verified on a test post: publishing a `relatedPostIds`-only change does NOT move
  `lastPublishedDate` or the page's "Updated:" label (a content republish does: the label is public). 127 posts (mostly 2015-2020)
  have `hasUnpublishedChanges` and must never be published from a script. An empty post titled "Test" is live at `/post/_test`.
- `tests/` (pytest, `pytest.ini`): pure-function tests; run `.venv/bin/python -m pytest -q`.
  CI runs them on every push (`tests.yml`).
- `reports/ct_audience_personas_2026-09-25_src/build_report.py`: rebuilds the personas + audience-breakdown
  PDF (to `~/Downloads`, Playwright Chrome print). Section 1 is parsed from `frontend/components/personas-tab.tsx`,
  the single source for persona copy; section 2 from `datapoints.json` beside the script.
- `google_ads_pmax_assets.py --campaign <id>`: per-asset table (lifetime, last 30 d, Search-only CTR, Submitted
  Email) for any PMax campaign; the creative-audit starting point. Google Ads API v24 gotchas: no asset
  performance labels (judge on metrics), `DURING LAST_90_DAYS` is invalid (use explicit dates), `change_event`
  allows at most a 30-day window, `campaign_asset`/`performance_max_placement_view` queries must SELECT
  `campaign.id`.
- `reports/newsletter_send_strategy_2026-09-25_src/`: beehiiv send-strategy analysis (`fetch_data.py` ->
  `data/`, `analysis.py` -> `datapoints.json`, `build_report.py` -> the HTML; tests in `tests/`). beehiiv
  `publish_date` is UTC and the GA4 property clock is US Eastern. Per-ISP stats and A/B-test results are
  only in the beehiiv UI / MCP connector, not the v2 API; `unique_verified_clicks` is the bot-filtered count.
  Key finding (Aug 2026 split test): the same email got 31% Gmail opens from ohi.clearerthinking.net vs 5%
  from info@clearerthinking.net, so check the sending domain's Gmail reputation first when open rates move.
- `reports/ohi_open_rate_drop_2026-11-06_src/`: why OHI opens fell 45% -> 21% in 2026 (`assemble_data.py` -> `data.json`,
  `analysis.py` -> `datapoints.json`, `build_report.py` -> the HTML). Method worth reusing for any open-rate question: compare
  Gmail with Yahoo+Hotmail+Outlook+AOL INSIDE each send (iCloud excluded, Apple MPP flips it 8% <-> 89%); content, timing and
  audience hit both, so a falling ratio is Gmail-specific. Finding: the OHI domain's Gmail ratio broke between Aug 5 and Aug 18,
  2026 (0.62 -> 0.39), seven weeks after the main newsletter and its wide/low-engagement sends moved onto that domain; the old
  domain did the same in Jan-Feb. Reputation follows sending habits, not the domain name. Gotchas: beehiiv segments get edited
  with no history (trust recipient counts, not segment names); beehiiv `spam_reports` exclude Gmail (only Google Postmaster Tools
  has them); per-provider responses are 10-25 KB each, so pull them through subagents that write JSON; `GET /posts/{id}?expand[]=free_email_content`
  returns the email HTML; the GA4 `email_open` event (Igor's pixel, in every OHI since Aug 5, 2026) is an independent open count.
  That pixel also INFLATES GA4 `totalUsers`: each opened email is a "user" with no session, host, page or landing page. It has
  fired since March 2026, not Aug 5 (`email_open` users by month: Apr 504,070, May 9,705, Jun 8, Jul 65,109, Aug 331,204, Sep
  357,371, Oct 251,680, Nov 184,725). Nov 23 to Dec 22: totalUsers 256,670, activeUsers 79,490, totalUsers without `email_open`
  80,520; on a send day (Dec 15) 32,086 against 3,415. FIXED 2026-12-22 at Igor's request: "users" in this project is
  `ga4_client.USERS_METRIC` (`activeUsers`, the figure GA4's own reports call Users; 1.3% under totalUsers in pixel-free June 2026)
  plus the filter `ga4_client.website_only()`, which leaves out `email_open` by name. The filter is a guard, a no-op today: opens
  count as 0 active users and 0 sessions since July 2026, but only because of what the tracker sends (its June 2026 test sent 8
  opens that GA4 counted as 8 active users and 8 sessions, and the tracker's code is said to carry that change). Both are
  used by `ga4_audience_metrics` and the two daily-users functions, so by the snapshot (`ga4.users`, `ga4_daily[].users`), the
  Friday letter (`ga4_users`, recomputed live for every past week, so its comparisons stay like for like) and the reply bot's
  `ga4_metrics` tool. The Flow tab was never affected (`flow_model.WEB` requires a real landing page) and keeps `totalUsers`;
  `tests/test_data_layer_ga4_users.py` fails if a root script asks for whole-property `totalUsers` again. No page of the Vercel
  dashboard ever displayed the inflated figure. Any GA4 user count without a host, page or landing-page filter needs
  `activeUsers`; figures quoted in letters or sessions before this date for April, May or July 2026 onward are inflated.
- `reports/Large newsletter list management.md` (2026-11-09): how 1M+ newsletters run their lists and sends vs a read-only audit of
  CT's beehiiv account, 17 scored recommendations (memory note `project_large_newsletter_list_management_2026_11`). The Markdown is
  the single source; `reports/large_newsletter_list_management_2026-11-09_src/build.py` renders the HTML (score badges + glance table).
  Research notes and the audit (`ct_current_state.md`, 2026-11-06) are in `research_notes/Large newsletter list management/`.
  Proposals await Igor's approval; nothing on beehiiv was changed. Audit facts (Nov 6): 678k active subscribers against a 700k plan ceiling (800k and counted workspace-wide by Dec 11, see the cleanup plan entry),
  49% outside the six-month engaged rule, whole-list article sends resumed Oct 16, no sunset or win-back automation running, single
  opt-in, no Gmail complaint data anywhere but Google Postmaster Tools; the MCP `get_post_stats` returns split-test results.
- `reports/md_report.py`: shared Markdown -> standalone HTML page (base CSS, `timestamp()` for the subtitle) for report builders
  whose source is a Markdown file; pass extra CSS and Markdown extensions per report. Also the one home of the scored-ideas format
  (numbered `### N. Name` headings + a `**Score: X/10.**` line -> score badges and a glance table: `with_badges`, `IDEAS_CSS`,
  `IDEAS_EXTENSIONS`), imported by the Nov 9 list-management and Dec 11 cleanup builders.
- `reports/newsletter_topics_2026-10-02_src/`: 2026 newsletter topic breakdown; `classification.json` is the
  single source (edition grouping, topic, format, why each other send is excluded). Counting editions from
  beehiiv: one edition is often 2-3 posts (segment splits, domain splits, re-sends); post names are internal
  and can be stale (a duplicated post keeps the old name), so read `subject_line`; identify One Helpful Idea
  by title, not sender, because since Jul 2026 the main newsletter also sends from the ohi domain;
  `content_tags` are empty and the Wix blog has no topical categories.
- `reports/ct_sponsor_audience_report_2026-10-06_src/`: sponsor-facing "Clearer Thinking audience breakdown"
  (`fetch_data.py` -> `ga4_datapoints.json`; `build_page.py` holds the numbers AND wording in `content()` and renders
  `index.html` (Chart.js, styled like the published partner page https://igormscaldini.github.io/ct-audience-profile/);
  `build_pdf.py` renders the same `content()` as an A4 PDF in `~/Downloads` with the personas report's CT styling).
  Survey figures come from the personas `datapoints.json`; edit wording in `content()` only, then run both builders. Igor's rule (2026-10-06): sponsors get WHO the audience is (surveys + GA4 demographics), never
  send, campaign or performance numbers; a first PDF version with reach and past-sponsor click data was rejected.
  GA4 gotchas learned: age/gender/interests cannot be combined with any session-scoped filter (so no newsletter-only
  demographics); they cover only Google's signed-in subset and are thresholded; Aug 2026 (1.1M one-off viral visitors)
  must be excluded; newsletter-link visits by country are polluted by email scanners in data centres (Ashburn, Moses
  Lake, Des Moines, Singapore), so count `engagedSessions`, not sessions. The old "Engaged Reades - Open > 40%" beehiiv
  segment goes stale (recalculates only via the MCP `recalculate_segment`, not the v2 API); nothing reads it since 2027-01-01.
- beehiiv article drafts from a Google Doc (first done 2026-10-06, "The Supplement Paradox"): `duplicate_post` the
  latest regular article (keeps logo, audio/takeaways buttons, rating box, footer, email segment), then one
  `edit_post_content`. Quotes and "Argument" boxes are the team's blue-left-border `htmlSnippet` table. Title, hero,
  the two buttons and `custom_live_url` all point at the Wix post, which exists only once the team publishes it.
  The two buttons (audio, key takeaways) jump to `#viewer-<id>` anchors that differ per Wix post and are inherited stale
  from the duplicated draft (a missing id just opens the post at the top): read the ids from the live post's raw HTML
  (`id="viewer-..."`: the empty paragraph right above the audio player, and the takeaways collapsible; they are the Wix
  richContent node ids, so `GET /posts/slugs/<slug>?fieldsets=RICH_CONTENT` lists them: AUDIO, COLLAPSIBLE_LIST) and test on a phone
  width, because an anchor above the sponsor box leaves the player two screens down.
  Images: `save_image` wants a public URL; relaying bytes as base64 through the model corrupts anything above ~15 KB
  (verify by downloading + PIL decode) and public hosting via GitHub is blocked by the permission classifier, so reuse
  wixstatic/beehiiv URLs or leave a placeholder box. Doc export: `curl .../export?format=html` (link-shared, no auth).
- `tools_mock_data/mock_gt_export.py`: turns a real GuidedTrack CSV export (scratchpad only, never committed) into a
  mock file with the same columns and no real person's data; made 2026-10-14 for the AI Advisor volunteer. Delivered
  files: Drive folder "Data for AI Advisor - files" (id 160asOFgJnE5KENpkyXJbyRF1g54empem). The Drive connector can
  only receive content as model-typed text (Doc conversion dies above ~21 KB; .txt/.csv fine to 132 KB, verify by md5).
- Unanswered Questions in Psychology Prize (Clearer Research, $400 per winning question, voted by academic
  psychologists; cancelled if <40 submissions from unaffiliated academics): GT program 37281 (`adcd55g`) embedded at
  programs.clearerthinking.org/unanswered-questions-in-psychology/. Outreach email (spencer@clearerresearch.org,
  2026-09-28) says deadline Nov 10, 2026; the form still said Oct 10 on 2026-10-15: keep them in sync. Daily runs:
  `reports/uqp_daily_runs_src/build.py`; submissions-over-time chart (daily + cumulative vs the 40 target):
  `submissions_timeline.py` beside it. Reddit rules/sizes verified 2026-10-15 via a Redlib mirror (reddit.com
  blocks fetches); ranked list and bans are in the memory note `project_unanswered_questions_psychology_prize`.
  Form deadline fixed to Nov 10 on 2026-10-21 (source copy in `guidedtrack/`). Deadline extended to Dec 31, 2026 (Igor,
  2026-11-05); the live form was updated to Dec 31 that day in all three places (banner, Judging paragraph, rules
  timeline) and verified in the compiled run. The Sep 28 outreach email still said Nov 10. University newsletter outreach sheet
  (52 verified contacts, tiered, one draft each): `reports/uqp_newsletter_outreach_src/build_sheet.py` builds it from the
  research agents' JSON + an overrides file (both scratchpad-only, they hold named people's emails); sheet id in the memory note.
- `reports/year_end_appeal_theories_of_change_2026-10-19_src/`: donor-facing theories of change for the two 2027
  projects (free AI advisor, critical-thinking games) for the year-end donation email; `theories_of_change.md` is the
  source, `render.py` builds the HTML and copies the Markdown to `~/Downloads`. Tax: CT is not a 501(c)(3); the support
  page (checked 2026-11-16) says gifts under $1,000 are not tax-deductible and larger donors should email info@ for a
  tax-deductible route (mechanism unconfirmed): say so in any appeal.
- Goals in code (2027-01-01, when the 2027 goals became the working goals): `GOALS.md` holds the definitions, `goals.py` the numbers every
  Python reader uses (`GOAL_YEAR`, `GOAL_TARGETS`, `TRACKED_WITHOUT_TARGET`, and the readers of GOALS.md), `frontend/lib/goals.ts` the same
  numbers plus the rows of the dashboard's goals table (`goalFigures`). `tests/test_goals_in_step.py` fails when the three differ, so a
  target changes in all three together. The five goals: total revenue $180k, MRR $10k, 1,000,000 subscribers, 150,000 opens per campaign
  (200,000 until Igor lowered it on 2027-01-01), 310,000 engaged subscribers. Active paying subscribers and the "personality test" position were not carried over: the letter and the
  dashboard still show them, without a target (my choice, told to Igor). The revenue goal counts from January 1 of the GOAL
  year whatever period is selected: `fetch_snapshot.revenue_year_to_date(day)` is the one source of that figure (Stripe gross of
  `goals.goal_year_days(day)` + `manual_revenue_total(GOAL_YEAR)`) for `snapshots.revenue_ytd`, the Streamlit dashboard and the letter's
  `gather_goals`. The year is always `GOAL_YEAR`, never the year of the day asked about: a day before it begins counts 0, a day after it
  ends counts the whole year. Fixed 2027-01-02: until then the letter counted the year of its reference day, which on January 1 is
  December 31, so the letter of 2027-01-01 set all of 2026 ($103,628) against the 2027 target as "58%" and told Igor the DASHBOARD was
  wrong (it was not: its row reads `revenue_ytd` only when its `year` equals `GOAL_YEAR`). A letter claiming that a dashboard figure is
  wrong is a claim about the letter's own inputs first: compare with the live `snapshot.json`. Before 2027-01-01 the goal added ALL manual lines to the
  selected window's Stripe money, which on January 1 would have opened 2027 at $49k of last year's sponsorships. Engaged subscribers =
  the dynamic beehiiv segment named in `data_layer.ENGAGED_SEGMENT` (two or more newsletter emails opened in 60 days, on the list 60+
  days), found BY NAME: renaming it in beehiiv empties the dashboard row. The row shows the date of beehiiv's last count and says so when
  it is 3+ days old (`ENGAGED_STALE_DAYS`); whether beehiiv recounts a dynamic segment every day by itself was not yet observed.
- `newsletter_editions.py`: the one classifier of beehiiv sends into regular EDITIONS (One Helpful Idea + main article
  newsletter; same-US-Eastern-day sends summed, promos/reminders/debriefs/tests dropped by subject or internal title, 100k+
  readers, 15%+ opens). Powers the "Average Unique Opens Per Campaign" goal (`beehiiv_avg_unique_opens_per_campaign`, rolling
  90 days, last 3 days left out; Igor's definition 2026-11-13, GOALS.md) and is re-exported by the price sheet's `pricing.py`.
- `reports/sponsorship_price_sheet_2026-11-02_src/`: sponsor-facing price sheet (reach, cost at $25 CPM, weekly packages,
  availability). `fetch_newsletter_stats.py` refreshes the beehiiv block of `datapoints.json` (same-day sends grouped into one
  edition; promos and sends under 20k recipients dropped per post first), `build.py` renders the HTML + A4 PDF (~/Downloads);
  podcast/YouTube planning figures and the week-by-week availability are hand-edited in `datapoints.json`. Model sold since
  Oct 2026: one sponsor per week gets both newsletter editions + a podcast read + a YouTube read (~190k impressions, ~$4.7k),
  billed after the week with a sponsor-set cap. beehiiv gotcha: the posts endpoint's default order is not publish date, and with
  `order_by=publish_date&direction=desc` plus `platform=email` every post after 2026-10-06 went missing; filter on `status` only and page through everything.
- `reports/sponsor_copy_2026-11-02_src/`: giving-season sponsor copy (GWWC x4 weeks, FarmKind) as Markdown sources with
  `facts.md` (every claim's source) and `build_doc_html.py` (Markdown -> Google Doc via the Drive connector);
  `link_docs_in_sheet.py` writes the Doc links into column G of the "Sponsorships Schedule" sheet; do NOT run it as is:
  since 2026-11-05 the sheet has no "Copy doc" column and G is "Youtube", so it would overwrite that column (make it
  find the column by header first). `ace.md` = ACE Greatest Needs Fund match (runs Nov 14; Igor's own draft, lightly
  polished, Versions A direct / B emotional, each with a podcast read; show-notes links use
  `utm_source=podcast&utm_medium=audio`). The shipped copy is
  the 5-round reviewed version (Igor tried an unreviewed rewrite and went back). The Drive connector cannot edit a Doc
  body or untrash: any change means a new Doc, relinking the sheet and trashing the old one.
  House format for sponsor boxes: emoji + bold headline, 3-4 short paragraphs, closing line with the CTA links;
  host reads: Spencer first person, honest about his own relationship (he is not a GWWC pledger), URL spoken at the end.
  `farmkind_cd.md` (Versions C and D, from FarmKind's Instagram carousel and video) and `farmkind_ef.md` (Versions E and F,
  "animal supporter" angle) and `farmkind_gh.md` (Versions G and H, StoryBrand: reader as hero, FarmKind as guide; Igor's preferred
  frame: the reader reduces animal suffering with a low-cost, low-effort action, never "factory farming" or diet) are separate Docs, not linked in the sheet.
  Every sponsor-site link carries `utm_source=newsletter&utm_medium=email&utm_campaign=clearer_thinking` (Igor's rule, 2026-11-04).
  Instagram posts cannot be fetched from the sandbox (JS shell; mirror sites are blocked by the classifier): ask Igor for screenshots.
- Psychology Today blog ("Clearer Thinking Today", 13 posts): PT's Editorial Process page bans generative AI for authoring or
  editing contributor text (research and brainstorming are allowed) and the author certifies it per article, so never draft PT
  prose: deliver a writing kit instead. `reports/psychology_today_dsm_post_2026-11-05_src/` has the first one (`writing_kit.md`:
  format limits, script map, fact check, references) built from Spencer's video "Are Mental Illnesses Fake?" (`transcript.txt`).
- `wix/`: sources of the Wix custom-code embeds: `coaching_fab_www.html` ("Get Coaching Button", site-wide, hides on
  /coaching) and `contact_fab_coaching.html` ("Questions? Get in touch", /coaching only). Both open in a new tab.
  `settled_promo_web.html` / `non_trivial_promo_web.html`: sponsor boxes for a blog post's "HTML code" embed, copied
  from the beehiiv draft (web links tagged `utm_source=website&utm_medium=referral`). New Wix posts and beehiiv drafts
  are duplicated from the previous ones, so they inherit the last sponsor's box and links: check both. Blog HTML embeds
  use the custom width/height on desktop only; on phones Wix fits the height to the content (measured 2026-11-05).
  The usual leftovers (found 2026-12-24): the sponsor logo's link keeps last time's `utm_content` in both beehiiv boxes
  and in the Wix box, the beehiiv hero image keeps the previous article's link, and text links pasted into the Wix box
  lack `target="_blank"` (an embed is a frame, so they open inside it).
- Tip jar (first placed 2026-12-24, in "How set in stone is your personality?"; Spencer and Travis agreed to try it):
  `wix/tip_jar_web.html` (Wix "HTML code" embed, 940 x 525) and `newsletter_snippets/tip_jar_newsletter.html` (beehiiv
  HTML Snippet) are the sources, kept in step by `tests/test_tip_jar.py`. Copy is "Version 1 - Broad" of the Google Doc
  "Tip Jar Copy" (id 1xP6oJZsssYMwrUq5RjIAHhGjlcbqkbSIPoimLm63qUA, four versions; Travis finds 1 and 3 strongest).
  Each placement has its own Stripe `client_reference_id` (`tipjar_web_<slug>_v<copy version>`, `tipjar_nl_...`), saved
  on the Checkout Session of Payment Link `cNibJ00w343p1jTgX1ak00E`: count tips per placement with
  `Session.list(payment_link=...)`. Placed right after the article's strongest section. How: beehiiv = `insertAfter`
  with `<pre data-type="htmlSnippet"><code>` + the escaped block; Wix = `tip_jar_placements.py` (`--rank`,
  `--outline <slug>`, `--check`, `--apply`, `--remove`, the last three take `--only <slug>`), through the local Wix
  key. It works from `wix/tip_jar_placements.json` (one entry per post: the top-level block the tip jar follows, why,
  state), inserts the block as an HTML node (`containerData` width 940, height 525) between blank paragraphs,
  publishes, checks that nothing else in the article changed (puts the old content back if it did) and keeps the
  content from before in `wix/data/tip_jar_backups/`. `--apply` acts only on `planned` entries, so a removed one stays
  removed. Since 2026-12-26 the tip jar is in the 20 most visited articles, all copy Version 1; impact review on his
  calendar for 2027-02-24. Igor's two definitions, given that day after my first pass: blog articles only, never a
  tool page (a post that embeds a quiz or only announces one; they are listed under `not_articles` in the JSON, and
  `--rank` and `--apply` skip them), and "most visited" = GA4 views per month over the past 12 months (he chose it
  over my 90-day ranking after being told that it counts old one-off spikes; do not swap it back).
  Wix traps found on the way: `hasUnpublishedChanges` cannot tell whether someone has a pending edit, because opening
  a post in the editor auto-saves re-measured embed heights (131 of 640 posts carry the flag), so `pending_edit()`
  compares draft and live field by field and ignores those heights; the editor publishes the DRAFT, and an editor tab
  opened before an API publish saves its stale copy over it (the Dec 24 post's draft lost its tip jar that way;
  `--check` reports it); a republish moves the post's public "Updated" date; to try a rich-content change safely, copy
  the article into a scratch draft (`POST /draft-posts`), edit, compare, `DELETE /draft-posts/<id>?permanent=true`.
  Measured: in the 740 px article column the card is 501 px tall (Wix fits the frame to it) and 609 with "Other
  amount" open, which pushed the Tip button out of the mockup's 501 px frame, hence `fit()` (hides the description
  while that field is open); on a phone the card is 318 x 587. To look at a live embed with headless Chrome: embeds
  load only when scrolled to (`[data-hook="html-component"]`), and with a device scale factor above 1 a cross-origin
  embed is laid out at width / scale (the card looks half as wide), so test phone widths at scale 1. beehiiv adds its
  own utm parameters to the Stripe links and the amount still pre-fills; about 2 s after an API edit beehiiv saves the
  draft again and the hashes of blocks holding italics or emoji change while their HTML does not, so re-read before a
  second edit.
- `gtm/`: sources of the GTM-WGXZSLV Custom HTML tags (blog audio tracking; `coaching_fab_tools.html` = the
  "Get Coaching" floating button for programs.* pages, trigger scoped by Page Hostname, assessment in
  `reports/coaching_fab_tools_assessment_2026-10-19.html`). The container is SHARED by www (Wix) and programs.*.
  Since 2026-11-18 the button is an ALLOWLIST (Igor): it shows only on the tools listed on
  www.clearerthinking.org/clearer-thinking-tools (95 paths, written into the snippet by
  `gtm/coaching_fab_tools_list.py --write`; no argument = compare with the live page) plus a hand-kept
  `RESULT_PAGES` list (UPT and Rationality reports etc.); a tool's sub-paths count as the tool. The Cognitive
  Assessment intro is on the tools page but stays off (`KEEP_OFF`, Igor 2026-11-10). A new tool gets the button
  only after the script is re-run AND the snippet is re-pasted into the GTM tag (no GTM API access from here).
  `gtm.js` fetched with curl is not what browsers get (it lacked tags GA4 proves are firing): judge the container
  from a live page or GA4, never from that file. programs.* pages render GuidedTrack inline (no iframe) and load
  GTM from `google_analytics_guidedtrack_trigger.js` at the end of body; `personality-test.html` loads it only after
  the CTA. The container's Just Links trigger still has Wait for Tags on (2 s) on both hosts (checked 2026-10-19).
  GTM's Custom HTML compiler is ES5-only: no let/const, arrows or template literals, and no `function`
  declaration inside a block (if/try/loop), which fails publish validation; write `var f = function () {}`.
- `reports/upt_ranking_plan_2026-10-21_src/`: UPT "personality test" ranking diagnosis + plan (memory note
  `project_upt_personality_test_ranking_2026_10`). The 2026-07-21 intro-page launch hard-coded the title "Ultimate
  Personality Test | ClearerThinking.org" in the team repo's `template.liquid` (program.yml still holds the old "Free
  Scientific Personality Test..." title); Igor's fix branch `bugfix/2026-09-23/upt-seo-title-description` was merged as PR #9
  on 2026-10-21 (live title now "Free Personality Test: Myers-Briggs style, Big 5 & Enneagram"); the July
  title change did NOT cut CTR. Read mobile and desktop GSC separately for this query (mobile fell
  ~65% in the week of 2026-09-28, desktop flat), and the US separately from the rest: from 2026-10-22 (the day after
  the title + FAQ merge) the US sits at ~4.6 desktop / ~5.1 mobile (third organic result) while non-US stays ~9 and is
  57% of impressions, so the all-country GSC average still reads ~7. The Jun 2026 "TG @SEO_LINKK_ORDER" referring domains are link-dump
  spam, not CT's: no disavow. All other tool pages share `src/templates/program.liquid` (one footer link = ~150 internal
  links). PageSpeed Insights API quota is exhausted on the shared project: run `npx -y lighthouse@12` locally.
- `reports/supplement_paradox_paywall_results_2026-11-06_src/`: results of the first newsletter paywall (memory note
  `project_supplement_paradox_paywall_results`): `fetch_data.py` -> `data/` (gitignored: email hashes, reader feedback),
  `analysis.py` -> `datapoints.json`, `build_report.py` -> the HTML, `cross_check.py` = independent recount. The funnel joins
  beehiiv per-link clicks (the paywall link carries each reader's email hash), GT 38912 runs and the Stripe Checkout Sessions of
  the Payment Link (`Session.list(payment_link=...)`; one session per open of the link). beehiiv gotcha: the posts LIST endpoint
  truncates `stats.clicks` (25 to 37 rows where the single-post endpoint returns 52 to 349), so pull per-link clicks one post at a
  time. On the pitch page the Stripe `client_reference_id` is overwritten with a `ga-...` id on most checkouts.
- `reports/results_paywall_plan_2026-10-26_src/`: results-paywall plan for the UPT, Unique Traits and Rationality tests
  (memory note `project_results_paywall_plan_2026_10`): `datapoints.json` holds every number, `build_report.py` renders
  the HTML. Awaiting Igor's approval; nothing on the tools was changed.
- `reports/conversion_points_audit_2026-11-06_src/`: efficiency audit of the coaching floating buttons (www + tools), /coaching,
  /plus, the Cognitive Assessment page, the PDF, the Product Grid (GT 37774, called only by the UPT report 22897 in Igor's account;
  the Rationality report also shows it) and the in-tool coaching CTAs. `fetch_data.py --raw-dir <outside the repo>` (raw files hold
  emails and browser fingerprints) -> `analysis.py --raw-dir` -> `datapoints.json` (aggregates) -> `build_report.py`. Findings
  and open fixes: memory note `project_conversion_points_audit_2026_11`. GT exports used: subscribe 34235, cognitive intro 31137
  (it stores utm params, gclid and `gad_campaignid` per run). Stripe Checkout Sessions carry `ga_client_id`/`ga_session_id`
  metadata; product is told apart by `success_url` (typ-ct-ambassador = CT+ sign-up flow, members-only-content = article paywall,
  to8e8we = Cognitive, craftmypdf = PDF, two sessions per PDF); the health check leaves ~3 unpaid CT+ sessions a day.
- `reports/welcome_drip_copy_2026-10-28_src/`: personalized copy for the beehiiv "[Drip Campaign] New Subscribers" automation
  (`drip_copy.md` is the source; `build_doc_html.py --split` renders the three Google Docs, Drive folder
  "New Subscribers drip copy (2026-10-28)"). Branch on the custom field `last_tool_tried` (display names, 98% filled);
  `first_tool_tried` is never populated. Checked 2026-11-06: the old "Big news" copy is still live (its mangled link was
  fixed in the Oct 28 republish; the "Tried Attraction Study" automation that also sent it is gone) and unsubscribes 1.4%
  per send; email 4 has not sent since 2026-07-08 because its branch tests a tag that no longer exists. beehiiv's
  automation `click_rate` is unique clicks / unique OPENS and counts footer preferences/unsubscribe-link clicks (84% of
  "Big news" clickers) plus ~20-25 scanner mailboxes that click every link: judge emails on per-URL unique clicks
  (`list_automation_emails` with `include_stats`, a 2 MB response to parse from the saved file).
- `.claude/skills/ct-infographic/` (skill, 2026-11-06): redraws any image or diagram in CT's flat infographic style as HTML -> PNG
  (~/Downloads). Its kit `scripts/ct_infographic.py` is the single source for the palette, title, logo footer and export; each
  graphic is a `reports/<slug>_<date>_src/build.py` that imports it (first one: the integrative-complexity staircase, landscape +
  square). `Branding assets/` (logo files, Jan 2025 style guide PDF) is gitignored, so the skill carries its own logo copy.
- `.claude/skills/ct-carousel/` (skill, 2026-11-20): article -> Instagram/LinkedIn takeaways carousel (4:5 PNGs for Instagram + one PDF for a LinkedIn document post, owl closing slide) + LinkedIn/Instagram/X captions. `scripts/ct_carousel.py` is the single source of the LOOK (Igor: it must never drift; `tests/test_ct_carousel.py` pins its hash); each carousel is only a `reports/<slug>_carousel_<date>_src/carousel.json` of wording.
- `.claude/skills/ct-podcast-quote/` (skill, 2026-11-20): podcast episode -> 10 verbatim candidate quotes -> 10 voter subagents -> Igor picks from the top 3 (he rejected the first vote winner) -> 4:5 quote PNG. Look fixed in `scripts/ct_podcast_quote.py` (CSS hash pinned in `tests/test_ct_podcast_quote.py`); each post is a `reports/podcast_quote_ep<N>_<date>_src/spec.json`; `transcript.txt` beside it is gitignored.
- `.claude/skills/ct-writer/` (skill, 2026-11-27): the single source of CT's copy voice (reasoned, scientific, plain, ONE lightly poetic beat; Igor picked the middle of three samples, kept in `references/voice.md`) and the gate against generic or AI-sounding copy, which is the failure Igor named. Scope he set that day: it DRAFTS pages, in-tool text, ads and social captions; it only line-edits emails, sponsor boxes and host reads (still written by the `popova-ferriss-writer` agent or the house sponsor format, then reviewed); articles get critique notes, never prose. `scripts/copy_lint.py` (tests: `tests/test_ct_copy_lint.py`) is the single source of the banned words and patterns: a RULE finding (em dash, "ClearerThinking", "modules", self-praise, "proven") fails the run, a TELL needs a rewrite or a stated reason; feed it plain text, not HTML or GuidedTrack markup. The ad, carousel, podcast-quote and landing-page skills point to it for voice. Test cases: `evals/`.
- `landing_pages/astrology_prize/` (2026-11-06, DRAFT: prize, rules and URL not approved, nothing published): Randi-style publicity-stunt page in the CT brand (white, Avenir, main blue, orange and gold accents), "$10,000 for the first astrologer who can match 11 of 12 strangers to their birth charts" ($100,000 on Nov 6, cut to $10,000 by Igor on Nov 10, when he also had the scoreboard strip and the blind-guess game removed) (round two of the 2024 Astrology Challenge; the live 2024 test is programs.clearerthinking.org/astrology_challenge.html). `logic.js` is the single source for the prize, pass mark, 2024 study figures, odds, share links (`node --test landing_pages/astrology_prize/logic.test.js`); the copy in `index.html` is static and `tests/test_astrology_prize_lp.py` keeps it in step; `build_og.py` re-renders `og.png` from `og_card.html`. Hosted for review since 2026-11-10 at https://igormscaldini.github.io/astrology-prize/ (public repo igormscaldini/astrology-prize, local clone `../published-pages/astrology-prize`); edit here and run `landing_pages/astrology_prize/deploy.sh`, which copies the five hosted files and pushes (never edit the Pages clone by hand). The canonical/og tags point at that Pages URL. To launch for real: remove `class="is-draft"` and the noindex tag together, set the final URL in the canonical/og tags, connect the email form.
  IMPORTANT: CT has NOT debunked meditation. The 2022 Waking Up study was supportive (about 1 in 10 learned nondual mindfulness); the debunks are the two astrology studies (sun signs, Jan 2024; 152 astrologers, Aug 2024, best score 5 of 12, $1,000 prize unclaimed). The 2024 report's chance table has a typo (8 correct by luck is 0.05%, not 0.01%).
- `unstuck/` (merged 2026-11-10 with history via `git subtree`): the Unstuck procrastination tool. THE LIVE TOOL IS
  https://programs.clearerthinking.org/unstuck/ (GuidedTrack program in the team repo's page, still `noindex`); the old web
  prototype at igormscaldini.github.io/unstuck-prototype/ is retired, never share that link (`unstuck/deploy.sh` only
  republishes that retired copy into `../published-pages/unstuck-prototype`). AI proxy `unstuck/unstuck-suggest-api`
  (OpenAI since 2026-11-30, was Gemini; Vercel project unstuck-suggest-api; its README has the callers, limits and env vars; `bash rollout.sh` sets them
  and deploys); its `.env`, `.env.gt-key` (the secret GT key) and `.vercel` are local-only, gitignored. Never `git pull --rebase`
  over an UNPUSHED subtree merge: it flattens it onto the repo root.
  GuidedTrack version (2026-11-10): `guidedtrack/Unstuck.gt` (GT 39188, key `qupjhe3`) calls the subprogram
  `guidedtrack/Unstuck - owl.gt` (GT 39187, owl card drawn in CSS). "Suggest with AI" goes through the GT service
  `unstuckSuggest` (Settings -> Services, headers `X-Unstuck-Key` + `X-Proto-Token`, added server-side); `?fast=1` shortens every
  timer and the AI cap. Page `/unstuck/` = team repo PR #14 (noindex + out of the sitemap while in tester review). IMPORTANT: since
  2026-11-30 the GT program is the ONLY version (Igor): every change goes to `guidedtrack/Unstuck.gt` (+ the owl subprogram);
  `unstuck/index.html` is retired history and `tests/test_unstuck.py` tests the GT source only. Test runs carry `fast = 1` / `src = qa`.
  Plan-the-next-round (2026-11-30, implementation intention): once a day after a finished round the program asks when the person
  will use Unstuck next; a picked time (`*type: calendar` + `*time: yes`, added to `calendar::date + 1.days`) becomes links to the
  team repo endpoint `api/program-helpers/unstuck-calendar.mjs` (`to=google` 302 to a Google Calendar template, `to=ics` an .ics
  file; it parses the text GuidedTrack prints for a datetime, "December 1st, 2026, 3:24 PM"; vitest unit test beside it, run with
  `node node_modules/vitest/vitest.mjs run api/program-helpers/unstuck-calendar.test.mjs`). Links back carry `src=calendar` /
  `src=bookmark`, so returns are countable in the run export (`src` is read from the URL). GT facts verified 2026-11-30 in a scratch
  program (created with `POST /programs`, deleted with `DELETE /programs/{id}`, both basic auth): a datetime prints as "December 1st,
  2026, 3:24 PM" in the visitor's local time, `"{d}".split(" ")` works on it, a date plus a time-only answer adds up, `.encode("URL")`
  exists, and the calendar widget is bootstrap-datetimepicker with no text input (automate it by clicking Next for the default).
  Persona test (2026-11-30, `reports/unstuck_persona_test_2026-11-30_src/`, 36 issues) fixed the same day; GT facts it taught:
  `.encode("URL")` leaves `& # + = ?` alone (fixed by split-and-rebuild, `urlFixes`); `datetime - calendar::now` is a duration
  `*countdown` accepts (negative = moves on at once), so timers store `timerEnds` before the restart point and survive reloads;
  durations cannot be compared; anything reset at the top of a page is reset again by the back arrow (`planKind` lost the
  reminder), so reset per-round state in the once-only round credit; a checkbox list's `.size` misread as 0, count from flags.
  Community (2026-12-01, cut back 2026-12-24): the SCOREBOARD WAS REMOVED from the page and the program on 2026-12-24 (Igor);
  what remains is the share button and email reminders (Resend, OFF until Igor sets RESEND_API_KEY + REMIND_FROM). The server
  code and data of the scoreboard are still in the proxy project, unused (`api/board.js`, `api/remind.js`, `api/admin.js`,
  Upstash Redis free plan): the page reads `GET /api/board` once per load only for `features.reminders`, and the program posts
  a finished round only for reminder subscribers. Page script = `unstuck/assets/host/community.js` (name kept). MORE MENU (Igor
  2026-12-26, in place of the row of icons): one "More" button on every screen opens a list: Track your progress, Reminder emails (only
  when the server says email is set up), Share Unstuck, Get Coaching (a link to clearerthinking.org/coaching in a new tab,
  `utm_source=tools&utm_medium=banner&utm_campaign=unstuck`, kept under 100 characters) and Reset everything. The three program entries
  click the GuidedTrack `*navigation` items ("Track your progress", "Reminders", "Reset") from ANY screen. Measured on the live page that
  day, correcting what this file said before: an item opened during a `*countdown` does NOT leave the countdown running behind it
  (nothing jumps while the item is open or after a Reset, the countdown page counts down what is left on the way back, "Time's up"
  shows once and on time; only the back arrow orphans a countdown). The real trap is an item opened from another item's screen:
  GuidedTrack then returns to that screen for ever. So the script leaves the open screen first by its exit answer (`MENU_EXITS`, kept in
  step with the program by `tests/test_unstuck.py`) and greys the three entries out on the two typed screens (minutes, email form),
  which have none. A menu screen = bar hidden by NAV_HIDE and no `#countdown` in the page. Preview page changes without a push:
  Playwright serving the local `style.css` and `community.js` for the live page and swapping the card's menu block in the DOM (a
  redirected load is not routed, and the tool comes back from GuidedTrack's sign-in redirect).
  LIVE since 2026-12-26 on Igor's "push it" (his yes to the sequence named to him: branch, preview check, merge, program pushes; the
  rule never to push `main` from an agent stands): team repo PR #25, squash-merged as `ba8f0f74` once its preview passed, then
  `Unstuck.gt` (the line after a finished round now points at More) and the tester survey (two such lines) pushed. Live sources
  equal the repo; checked on the live page at desktop and 390px. Order used: page first, programs after. Track your progress
  (2026-12-24): time on the task = 10 minutes per finished round (`roundOfTask * 10`), steps finished, an optional time goal
  (`goalMinutes`, 10 to 6000, cleared by a new task and by Reset), and one line with the time after every finished round.
  DESIGN RULE (Igor, 2026-12-24): always a blank line between paragraphs; in GuidedTrack two text lines one under the other
  are ONE paragraph, so `tests/test_unstuck.py` fails on adjacent prose lines, and the page's paragraph gap is 16px.
  Path walk (2026-12-24; `reports/unstuck_path_walk_2026-12-24_src/`: four browser testers, 15 program fixes, 15 scored clarity suggestions that await Igor). The fixes went LIVE on 2026-12-25 (GT 39188, on Igor's approval of that one push; commits `6902329`, `c25020d`, `dcb9ca6`) and were checked on the live page: no freeze, a reloaded round ends on "Time's up", the AI-limit line shows. The rest was done on his "yes to everything" of 2026-12-25: the suggestion server (deployed) and the program (a second push: `aiShown`, Reminders rebuilt) are live and checked on the live page; the eight page fixes are team repo PR #24, squash-merged on his "yes, merge it" that evening (a yes for that merge only; the rule never to push `main` from an agent stands) and checked on the live page at desktop and 390px. He dropped the AI step-size finding; the 15 clarity suggestions stay unapplied by his choice. Nothing from the walk is open. Two GuidedTrack traps of any program with `*navigation`, each bisected in programs of about 20 lines:
  (1) a `*countdown` that was running when the page was reloaded (or the tab left and reopened) restarts the WHOLE PROGRAM from the top when it ends. So the program records where the person is (`resumeAt`) and a block before `*label: newTask` jumps back there. Never clear the marker on the way: the recovered page starts from the top again on every reload or back arrow.
  (2) after a reload, a menu item FREEZES THE TAB (100% CPU) when anything that can start a page (`*if`, `*while`, `*for`, `*program`, `*service`) runs between the answer that closes the item and the item's end, even an `*if` that is false; and an item opened while a menu page is the current page returns to that menu page instead of the tool. So in "Track your progress" and "Reset": a closing answer is the item's last line or jumps to the label on its last line (`trackEnd`), every menu page hides the bar (NAV_HIDE; the page's More menu reads it), and the questions a person leaves by carry `*back: no` on a page that starts with `ut-anchor`. `tests/test_unstuck.py` (`menu_item_problems`) checks all three. The Reminders item has that shape too since 2026-12-25 (labels and `*goto`, no `*while`). Its sign-up `*service` sits on the page after a `*page` form, which re-runs from its top on a reload, so it runs only when a form was asked for (`remindAsk`) or the typed address differs from the last one sent (`remindLastTry`); `*back: no` does nothing on the questions of a `*page`, so the back arrow leads from that page to the form. Its screens for a server that says yes (sent, pending, on, stop) were only walked on a throwaway copy with stand-ins for the three `*service` calls: walk one real sign-up when Igor sets RESEND_API_KEY + REMIND_FROM. AI: `aiShown` (the suggestions shown for the step, created where it is used, cleared by a new task, a saved step and Reset) goes to the proxy as `shownSuggestions` (it keeps the 5 most recent), so another suggestion is a different action. Page CSS facts from the live DOM (2026-12-25): an unticked GuidedTrack checkbox `span[role="checkbox"]` has NO `aria-checked` attribute (write `:not([aria-checked="true"])`); GuidedTrack offsets the box with `right: 16px` and caps its label at `max-width: 85%`; "Other (please specify)" is `li.edit-answer .form-control`; the cause page's own `<style>` in the program outranks style.css unless the selector there carries more classes; margins that touch collapse (prompt 6px and tip 10px gave 10px, not 16), so measure a gap on the preview with `getBoundingClientRect` instead of adding margins.
  Also verified: `*goto` from the top level into a label nested in an `*if` works; a `*goto` to a label with nothing after it ends a menu item cleanly; a throwaway copy has no `*service` (the AI button hangs there), so AI paths can only be checked on the live program. Test a change on throwaway copies first (`POST /programs` for the three programs, the `*program:` calls renamed, deleted afterwards).
  Tester survey for Positly (2026-12-24): `guidedtrack/Unstuck - tester survey.gt` (GT 39575, key `9rrbjpn`, run URL
  https://www.guidedtrack.com/programs/9rrbjpn/run): 32 questions (31 saved answers and the wait page's hidden countdown question) around a 10-minute wait page, ends with Positly's
  `*program: EndOfActivityButton`; its `testerCode` reaches the tool as `?tester=` (column `tester` of the Unstuck export), which
  joins the two exports; `?fast=1` = 5-second wait. A preview needs its URL in the program's allowed pages (`POST
  /programs/39188/pages`, delete it after the merge; only the live page and localhost are listed since 2026-12-25). A chat was built and
  dropped (Igor: distracting). GT strips `data-` attributes from *html, so values reach the page as text in hidden spans.
  The Vercel CLI's default scope is sparkwave-team: pass `--scope igormscaldini-gmailcoms-projects` for this project's
  integrations (a stray free Upstash "unstuck-board" was created on the team by mistake; removal needs Igor).
  Completion code for testers (Igor, 2026-12-29, simplified by him on 2026-12-30; LIVE since 2026-12-31 on his "deploy
  those changes"): the subprogram `guidedtrack/Unstuck - tester code.gt` (GT 39637, key `4s5ffff`, Spencer is its editor)
  holds the list of 100 valid codes (`proofCodes`) and shows one to ANYONE who has earned it (a full round plus an AI
  suggestion), and nothing before that. No link parameter marks a tester:
  Igor removed the `?tester=` ID on 2026-12-30 ("get rid of this ID in the URL"), and with it the checklist card and any
  matching of codes to people. Its switch `proofOn` (1 = show) MUST GO TO 0 BEFORE THE PUBLIC LAUNCH, or every visitor who
  earns a code is told to paste it into a survey. THE ROUND IS WORKED OUT BY THE SUBPROGRAM from `timerEnds` (set once at
  `startTimer`: never clear it), as `calendar::now + 5.seconds > timerEnds`, and NOT from a flag set on "Time's up": the
  first live version did that and lost the code when the page was reloaded right after "Time's up" (fixed the same day,
  see the late-save fact below). `Unstuck.gt` only sets `proofAi` on either answer to an AI suggestion and `proofAiTried`
  when the AI could not answer; it calls the subprogram on FIVE screens (first, step, "Time's up", round-done, last) and
  sets nothing on "Time's up" (tests guard both). THE CODE HAS TO BE ON "TIME'S UP": Igor's own test (2026-12-31, run
  23796219) took the AI's step, sat the round out and stopped on "Time's up. How did it go?" with no code, because the
  first live version only showed it on the screens after that question. The fifth call sits above that question and
  below the page's first content (so the page still restarts at the style block and has no back arrow); live since
  2027-01-01 on his "push", checked on the live page at desktop and 390px (code before any answer, Copy code button,
  same code after a reload and on the next screens, nothing without an AI suggestion). Lesson: show the code on the
  screen where the last condition is met, and walk the path a person takes, stopping where they would. The code (`proofCode`,
  `proofAt`) is picked once and survives a reload, a new task and Reset. THE SURVEY IS TRAVIS'S: he builds the Positly survey
  and run himself and was given the codes, so his program holds a second copy of the list (a change to `proofCodes` must
  reach him), and our own tester survey (GT 39575) has no code question. Copying: GuidedTrack lets nothing in a program copy
  or select text, so the page does it (`community.js` `addCopyCode`, a rule in `style.css`); that page change went live
  with team PR #27 (squash-merged 2026-12-31 on his word). DEPLOY ORDER for a change to both programs: push "Unstuck -
  tester code" BEFORE "Unstuck" (a `*program:` call to a program that does not exist breaks it); Spencer is an editor of
  every Unstuck program but the survey (his rule). The codes are not secret (the browser receives
  the list, this repo is public): they keep honest testers on track, nothing more. Igor's copy of the list:
  `~/Downloads/unstuck_completion_codes_2026-12-29.txt` (made from the subprogram's source; remake it if the list changes).
  LATE SAVE (measured 2026-12-31 on the live page, the bare run link and a scratch copy): GuidedTrack saves a run's
  variables a few seconds after an answer. A reload within about 3 seconds of answering brings back the variables of the
  page before (lost at 0.3 s, mixed at 2.7 to 4 s, kept at 8 s) while the position stays on the new page, which then
  re-runs from its restart node. So anything set by an answer, or on the page it leads to, can be undone by a quick reload:
  derive state from values saved earlier where it matters, as the code does. It also undoes existing answers: measured
  on the live page, "I've finished the whole task" then a reload 0.3 s later shows "Round 1 on this task: done" instead
  of "That task is done" (kept at 8 s). The round count, time and owl stay right, because the round-done block re-runs
  from the same rolled-back values. Not fixed, told to Igor 2026-12-31, his call. A browser test of a reload must reload
  within a second to catch this.
  GuidedTrack facts found on 2026-12-29 (scratch programs, deleted): a duration cannot be compared with a number even after
  `.to("seconds")`, which returns a duration, but two datetimes can; `*html` strips `user-select` (in `<style>` and inline),
  `<input>`, `<textarea>`, `<label>` and `contenteditable`; guidedtrack.css sets `user-select: none !important` on
  `.program_container *` up to 768px wide; `POST /programs` answers without the new id (look the program up by name); a
  checkbox question's Next is `li.submit`.
  Design (2026-11-30, CT Visual Design Guidelines: Avenir/Inter, blue #0885f8, gold, orange, dark accent #233b47, cream #f9f1e3):
  `unstuck/assets/` is the single source: `owl-1..7.svg` and `cause-<key>.svg` are the original prototype's hand-coded drawings
  (Igor, 2026-11-30; the Recraft sheets in `src/` and `assets/split_sheets.py` are retired history: never run that script, it
  would overwrite the owls). Owl drawings changed on 2026-12-26 at Igor's request and LIVE since that day (team repo PR #26, four image files, no program push): the eggs of stages 1 and 2 at half size, eggshells beside the hatchling (3), glasses on the full owl (7; he rejected a first version that held the logo's magnifying glass). `reports/unstuck_owl_redesign_2026-12-26_src/build.py` is the source of those four drawings (it scales the egg, lays Recraft's traced eggshells over the tool's own owl code, and draws the glasses as plain shapes measured from Recraft's picture, because the tracer returns an added object as one blob with the owl painted back over it); `tests/test_unstuck_owl_redesign.py` keeps `unstuck/assets/owl-N.svg` equal to its output. Recraft facts (connector, his personal account, Free plan): an image edit costs 7 credits (`nano_banana_3` was refused on its third call that day, `nano_banana_2p1` worked), vectorize costs 1; about 36 credits left.
  Review round (2026-12-26): the Google Sheet "Unstuck: review map" for Spencer and Travis (its id is in the memory note `project_unstuck_prototype` and in the ignored `data/sheet.json`) comes from `reports/unstuck_review_sheet_2026-12-26_src/`: `review_content.py` holds every screen's wording, where each choice leads and the flow map; `review_sheet.py` creates the sheet (`--check` reads it back, `--rebuild` refuses once a feedback cell holds text); `review_owls.py` makes the PNG copies of the owl for the sheet and the strip for the email. `tests/test_unstuck_review_sheet.py` fails when a line quoted there leaves the program, so a wording change to `Unstuck.gt` means updating `review_content.py` and running `--rebuild` while the review lasts; once it is over, retire that folder and its test instead of keeping them in step. Spencer is an editor of GT 39188, 39187 and 39369 since that day (collaborators: the form on `/programs/{id}/settings/collaborators` posts `emails` and `privilege` to `/programs/{id}/backstage_passes` with the page's CSRF token and a cookie jar). Sheets facts found: `IMAGE()` of an outside URL answers #REF! until an editor clicks "Allow access" on the sheet's banner (once per spreadsheet), so wrap it in IFERROR with a link; automatic row height ignores merged cells, so set those heights yourself; a tab downloads as PDF with the shared token (`/export?format=pdf&gid=<tab id>` with a Bearer header), which is the way to look at a sheet without a browser.
  `assets/host/template.liquid` + `style.css` are the /unstuck/ page in the
  team repo (a standalone template like the UPT's, restyling GuidedTrack's DOM; main.css there uses `!important` and id-heavy
  selectors, so overrides carry `.ut-body` + `!important` and one more id). `unstuck/sync_host.sh` copies template, CSS and images
  into the team repo's `src/data/programs/unstuck/`; commit and push there on the feature branch, never edit the copies. The GT
  programs load the images from `https://programs.clearerthinking.org/unstuck/img/` (owl card = background-image per stage in
  "Unstuck - owl"; the cause page's icon grid is a page-local `*html <style>` keyed by answer position), so DEPLOY ORDER is team
  repo first, GT push second. Preview GT styling before a push by injecting the CSS into the live run (scratch script idea:
  `add_style_tag` + swap `.uo` innerHTML). The team repo build needs many secrets locally; use the branch's Vercel preview URL
  (`...-git-<branch>-sparkwave-team.vercel.app`, from the Vercel bot's PR comment) instead.
- `reports/thoughtsaver_retention_cohorts_2026-11-11_src/`: Thought Saver (Samar's app, GA4 property 253193728) day-by-day sign-up cohorts
  (`fetch_data.py` -> `data/ga4_pull.json`, `analysis.py` -> `datapoints.json`, `build_report.py`). Igor's scope (2026-11-11): ONLY the 13
  events in Samar's sheet 13UFJobdGF4_Wex55sPZF4gOtohCGXE0_J_pVhh3mT1M, data from Oct 11, 2026, one cohort per day; report filtered to ad users
  (2026-11-12: `firstUserMedium` = cpc, the marker agreed with Samar; all Google PMax "[MAX] User Acq. - Classic") vs everyone else. Use GA4 CLOSED FUNNELS
  (v1alpha runFunnelReport; step 1 = account_created with `hostName` + `date` field filters), one 2-step funnel per later event: requiring
  return milestones in order undercounts (cross-device), and first-visit cohorts without a funnel are contaminated by old users on new
  devices. Property gotchas: event retention is TWO MONTHS (funnels return nothing older), localhost/Vercel previews report to it (filter
  hostName), funnels cap at 10 steps and 15 breakdown values; a BigQuery export exists (project 200310840257) we have no access to.
  Thought Saver Google Ads = customer 9679377392 (reachable with the shared token, login_customer_id = itself); read-only GAQL helper and
  audit pull in `reports/thoughtsaver_google_ads_audit_2026-11-12_src/`. Only the ENGAGEMENT goal is biddable (the 13 sheet events with
  stepped values), so the legacy primary actions do not affect bidding. Ads `account_created` matched GA4's ad sign-ups (88 vs 87, Oct 11-Nov 10).
  2026-11-12 changes (`apply_changes.py`, log + true originals in `changes_2026-11-12_1612.json`): 6d value $1 -> $85, onboarding_entered and 5
  old GA4 actions made secondary, search themes re-aimed at diary/journal/planner/habit tracker. API limits found: UA, Smart-campaign and
  Android-install actions and VIDEO campaigns reject mutates (UI only); counting_type of GA4-imported actions is immutable (set in GA4); a
  field mask built with protobuf_helpers.field_mask drops fields set to False/0, giving a silent no-op "ok": list mask paths by hand.
- `reports/ct_plus_perks_banner_2026-11-18_src/build.py`: the CT+ perks banner shown at the end of tools, rebuilt without the Life-Changing Questions deck tile (the deck stopped being a CT+ perk on 2026-11-18; memory note `project_lcq_deck_perk_removal_2026_11` has what was changed and what is open). It moves the original's tiles pixel for pixel (`compose_row`); the original PNG is kept beside it. Live image (7 perks: no deck, no T-shirt, Igor's choice): https://images.guidedtrack.com/ct_plus_perks_banner_7_xvenong.png in the LCQ tool (GT 9306) and the UPT report (GT 22897). The Rationality, Philosophical Beliefs and Time & Money tools still show the old `List_of_perks_2x.png`: their main programs (GT 1225, 15137, 2390) are Igor's, but the banner sits in the report subprograms they call ("Rationality type quiz report", "Results for Learn Your Philosophical Beliefs", "Time & Money Calculator Report"), which are not in his account.
- `reports/subscribers_by_month_2026-11-18_src/`: new subscribers per month in 2026 with Ads and the Who Attracts You study taken out (Igor's question, 2026-11-18). `fetch_data.py` walks every 2026 subscription with custom fields into `data/` (gitignored, no emails; 381k records, ~50 min), `fetch_cross_checks.py` pulls Google Ads + GA4 monthly/daily series, `analysis.py` holds every rule -> `datapoints.json`, `cross_check.py` = independent recount + completeness vs beehiiv growth, `report_notes.py` = wording, `build_report.py` = HTML. Result: ~79.4k kept of 366.8k (Jan 1 - Nov 17); a normal month is ~5-7k. Rerun all five in that order to refresh. Since 2026-11-19 it also has the net change per month without manual imports (routine pre-Mar-10 tool uploads count as sign-ups), whole-list unsubscribes per month (118k; 1.4-2.0% of the list in a normal month, 2.6-4.7% in the study's wave months) and a search for deletions (none found): `beehiiv_growth.json` holds the connector's daily subscribed/unsubscribed series and weekly list size (typed in, verified by chunk totals and the weekly reconciliation), `fetch_dashboard_history.py` reads the list size the dashboard recorded each day out of git.
- `reports/top_tools_ranking_2026-11-19_src/`: top 10 tools by GA4 unique users, published (noindex) at https://igormscaldini.github.io/ct-top-tools/ (public repo igormscaldini/ct-top-tools, clone `../published-pages/ct-top-tools`). Refresh: `fetch_data.py` -> `cross_check.py` -> `build_page.py` -> `deploy.sh`. `ranking.py` holds every rule: tools = the cards of the tools page hosted on programs.*; a tool's pages = any spelling of its path + sub-paths + `ALIASES`; partner copies (`/p/<partner>/`) are left out (Igor, 2026-11-19; `--partner-copies` adds them); `EXCLUDED` = Who Attracts You? and the Cognitive Assessment (Igor's choice). GA4 facts found: users cannot be summed across spellings of one page, nor assumed to overlap (`/unique-traits-test` and `/unique-traits-test/` hold two almost disjoint halves of its visitors), so each tool gets one in-list query; `totalUsers` is an estimate and two queries over the same people differ by ~0.01%; 111k of the UPT's 205k users in the 12 months to Nov 18, 2026 came from PMax ads in Nov-Dec 2025.
- `reports/top_content_2026_src/` (2026-11-23): top 10 articles (unique opens summed over every send + GA4 users from non-own-email sources) and tools (GA4 users) of 2026 for the year-end newsletter; `articles.json` is the hand-made article -> beehiiv send map (beehiiv's API has no live-URL field; the connector's `get_post` does). Re-run fetch_data -> fetch_ga4 -> analysis -> cross_check -> build_report after December. Opens are 99% of reach and track send size (whole-list sends since Oct 16).
- `reports/net_growth_diagnosis_2026-11-27_src/` (2026-11-29): why net subscriber growth goes negative + 12 scored fixes (memory note `project_net_subscribers_steady_state_2026_11`; nothing on beehiiv was changed, the fixes await Igor). Run in order: `fetch_subscriptions.py` (every 2026 subscription WITH per-person stats, 163 forged-cursor segments, ~31 min, resumable) -> `fetch_posts.py` -> `fetch_funnel.py` -> `analysis.py` -> `cross_check.py` -> `build_report.py`; `growth.json` (the connector's daily series) and `automation_stats.json` are filled by hand from the connector. Source rules are imported from the Nov 18 report's `analysis.py` (one source of truth). Method worth reusing: two walks of the same people, diffed, show who left in between by tenure and source (beehiiv keeps no unsubscribe date). Findings: the leaving rate falls with tenure (organic: 10 per 100 per month in the first two weeks, 1 after eight months); of 100 organic sign-ups 90+ days old 20 read, 28 never opened an email and 24 left; exits run 3.1-3.6 per 1,000 emails delivered since Aug; a settled no-event month is about -1.6k (-0.4k to -5k). Facts: `expand[]=stats` works on the subscriptions list and inactive records keep their stats (`total_received` = emails received before leaving); one send split by variant or domain is 2-3 posts, so merge per US Eastern day before judging how much of the list it reached (`day_editions`); blog article pages have no email field (rendered check 2026-11-27); the tools' email-gate wording lives in GT "Clearer Thinking - Brand Newsletter Subscribe" (32485, read through the Rationality test's compiled run); 5% of organic sign-ups are inactive within a day, before any beehiiv email (cause unverified).
- `reports/beehiiv_cleanup_2026-12-11_src/` (2026-12-11): beehiiv list cleanup PLAN (memory note `project_beehiiv_cleanup_plan_2026_12`). STEP 1 WAS DONE by Igor himself in the beehiiv UI on 2026-12-11, about 14:04-14:26 UTC (I changed no subscriber): group B (65,943) unsubscribed, group A (20,800) DELETED, not unsubscribed (the records are gone; beehiiv emailed him two segment exports at 14:06 and 14:08 UTC, contents unchecked); 590,843 active afterwards, workspace about 704k of 800k; the hold-back (554 hidden-open addresses, 18 past buyers in B) was not applied. The outcome is the `outcome_2026_12_11` block of segments.json and the update box on top of the report. Groups C to F (email first, January 2027) still await his decisions, and his "Don't remove anyone yet" still binds me for them. `plan.md` holds every word and names each number as `{{key}}`, `segments.json` holds every count and the rule behind it, `build.py` fills and renders `reports/beehiiv_cleanup_plan_2026-12-11.html` (tests: `tests/test_beehiiv_cleanup_plan.py`); `fetch_overlap.py SEG_ID ...` matches Stripe buyers and current members against segment members (counts only, ~15 min). The six segments "Cleanup A" to "Cleanup F" were deleted from beehiiv that afternoon at Igor's request (exact rules under `kept`, rebuild with `save_segment`); only "Cleanup A + B" remains. What they were: A = active but permanently suppressed (20,800) and B = 12+ months on the list, 20+ emails delivered, never opened or clicked, no sign of life (65,961) are the remove-now step; C = lapsed 180+ days (63,665) and D/E/F = other never-openers (46,608) get an email first, planned for January 2027. "Remove" = bulk Unsubscribe on the segment's Overview tab (status Inactive, record kept; UI only, the connector has no bulk action), never Delete. Method worth reusing: count any slice of the list in ~2 s by saving a STATIC segment through the connector (`save_segment`, read the member count with `get_segment`, then `delete_segment`) instead of walking subscriptions (Igor stopped a full-list walk that day as too slow); `GET /publications/{pub}/segments/{id}/results` lists member ids and matched the engine on all six. Facts found: 20 conditions max per segment; `days_without_opens_and_clicks` counts from sign-up for people who never engaged; permanently suppressed addresses still count as active; 215,515 active (31.8%) never opened or clicked anything; opens are invisible at Proton/Tuta/Hey/Duck addresses (21% ever opened vs 68% list-wide), so "never opened" proves nothing there; the plan limit (`get_workspace` `max_subscriptions`: 800,000 on Dec 11, 700,000 on Nov 6) counts the active subscribers of ALL publications in the workspace per beehiiv's help article (790,977 with the Dating App publication created Nov 18; whether the Enterprise contract counts that way is unconfirmed); a CSV re-import skips Inactive addresses, so the undo path is the API's bulk status endpoint (used 2026-12-13, see REPLY-TO-STAY below); 5 of the 92 paying CT+ members cannot receive CT email (4 Inactive, 1 invalid in beehiiv); removing never-openers adds no opens, and costs a few: about 1% of the never-opened 12-month core registers a first open per whole-list send (324 in a day, 704 in 7 days, 3,416+ in 30, probes of Dec 11), so without B goal 4 dips by roughly 600 opens per whole-list edition. Same afternoon, at Igor's request: ONE segment for step 1, "Cleanup A + B" (`AB` in segments.json; 86,743 = A 20,800 + B 65,943 on the recount); `check_union.py COMBINED PART ... [--inside SEG]` compares member ids (exact match that day; 554 of the 703 hidden-open addresses sit in B, the other 149 in D; tests: `tests/test_beehiiv_cleanup_union.py`). DSL limits met building it: no group inside a group (a top-level OR of AND branches works); the engine rewrites `NOT x AND NOT y` into a NOT group, so inside a branch negate per condition (`custom_field(..) NOT EXISTS`, `!= 'true'`, same count as the group form); `unique_clicks = 0` is redundant beside `unique_opens = 0` (0 active subscribers have a click without an open). The combined rule uses all 20 conditions, so a hold tag fits only by swapping out the 2025 disagreement-workshop condition (protects nobody in the core; the 7 active never-openers with that flag would get the tag). Telling a bulk Delete from a bulk Unsubscribe afterwards: deleted records answer 404 on `/subscriptions/{id}` and by_email, are missing from the day's `get_subscriber_growth` "unsubscribed" and their rows leave the dashboard suppression list (21,916 -> 1,176 that day); unsubscribed ones are `status = 'inactive' AND unsub_date >= DATE '...'`. The segment dropdown offers Delete right beside Unsubscribe. A bulk unsubscribe runs at about 3,300 records a minute, and static probes sit in `pending` for up to a minute while it runs. REPLY-TO-STAY EMAIL (2026-12-13; Spencer asked for a last-chance email to group B and Igor chose "reply to stay", Gmail thread "Heads up: what to expect from open rates over the holidays"): static segment "Cleanup B: unsubscribed Dec 11, 2026 (reply-to-stay email)" (65,773 = B members still at zero opens) and a beehiiv DRAFT post targeting it (ids, rules and the reconciliation in `segments.json` under `reply_to_stay_2026_12_13`); a second static segment holds 168 of the 170 B members who registered a first open AFTER the cut (Igor to decide: put back or email too). REACTIVATED the same day at Igor's explicit request ("resubscribe everyone in the segment"): all 65,773 Active again by 12:46 UTC, verified member by member (CT active 591,109 -> 656,879; workspace about 770k of 800k), no welcome email, no automation enrolment; outcome under `reactivation` in segments.json. Tool: `reactivate_segment.py SEG_ID` (resumable ledger in the gitignored `data/`; `--verify` reads every member's status back in ~3 min; tests `tests/test_beehiiv_reactivate.py`), which uses beehiiv's bulk status endpoint `PUT /publications/{pub}/subscriptions` with `{"subscription_ids": [...], "new_status": "active"}` (1,000 ids per call accepted; answers with a job, `GET /bulk_subscription_updates/{id}`, whose `error_log` lists skipped ids; the docs say it skips readers who unsubscribed themselves or complained when opt-out protection is on; a publisher's bulk unsubscribe reversed with 0 skipped). Igor scheduled the email himself for 2026-12-14 13:00 UTC. NOT done and each needs its own yes: reactivating the 168 late openers, removing non-repliers again. The group now gets every regular send unless a post excludes the segment (the Dec 13 funding-ask draft `post_e4045cd2-f6fd-4f83-9da9-1384a0e2f62a` excludes it). Both segments' rules test `status = 'inactive'`: never recalculate them, they would empty. Facts: `unsub_date` takes a datetime (`DATE '2026-12-11T14:00:00Z'`), so a bulk action can be isolated to its minutes and told apart from that day's ordinary unsubscribes; `BETWEEN` counts as two conditions; opens keep registering on Inactive records (late opens of the last send); the connector does not expose the reply-to address, and replies never pass through beehiiv.
- `reports/one_million_plan_2026-12-26_src/` (2026-12-26): plan and model for Igor's stated 2027 goal, in his words "for 2027 I want to reach 1 million subscribers" with "investment in ads as the main lever" (not in GOALS.md; memory note `project_one_million_subscribers_2027`). `inputs.json` holds every assumption, `model.py` the monthly list model (pure: today's list leaves at a falling monthly rate, each month's sign-ups follow the Nov 27 leaving curve, scaled per source by `leave_scales`), `plan.md` every word with `{{key}}` figures, `build.py` renders `reports/one_million_plan_2026-12-26.html` (tests: `tests/test_one_million_plan.py`, with a day-by-day recount of the baseline). Result: nothing changes = about 640k on Dec 31, 2027; the plan at middle estimates without more ads = about 767k; the remaining 233k costs $0.9M to $2.2M at today's ad quality or about $150k with worldwide ads. The lever sizes (low, middle, high) are my estimates, not measurements. Nothing was changed anywhere; it awaits his decisions (what the million is for, a first-quarter ad test of about $15k and the $50 cap, the welcome drip, the January cleanup, beehiiv's 800k ceiling). Facts found: beehiiv has no newsletter lists set up (an unsubscribe is all or nothing); Ahrefs on Dec 26: "personality test" 238k US and 642k worldwide searches a month (difficulty 70), "test de personalidad" 145k worldwide (19), "teste de personalidade" 22k in Brazil (2). The chart styles and tooltip of the Nov 27 report now live in its `charts.py` (`CSS`, `TIP_CSS`, `TIP_HTML`, `fill_page`) so other builders can draw the same marks; several report folders hold a `charts.py` or `model.py`, so load one by path with `importlib` under its own name, never through `sys.path`.
- `reports/youtube_thumbnail_patterns_2026-12-26_src/` (2026-12-26): visual study of the thumbnails of 14 "serious" YouTube channels (Veritasium, SmarterEveryDay and twelve of my choosing; 16 each = the 10 newest long videos + the 6 most viewed) against Spencer's channel (`@SpencerGreenberg`, id `UC1FD7JbC1p6PvlL0NBIiDtQ`), thumbnails only, at Igor's request (topic and title left out). `sample.json` = the videos, `coding.tsv` = what I read off each thumbnail by eye, `channels.json` = each channel's fixed elements, `report.md` = every word (`<<key>>` numbers, `[[strip: channel:labels | caption | options]]` thumbnail rows), `build_report.py` renders the HTML (tests: `tests/test_youtube_thumbnail_patterns.py`). 13 scored patterns; top: finish one fixed house system, one subject with nothing to read small, three words or fewer. It has NO click data, so it shows what those channels do, not what earns clicks; the proposed next step is mock-ups in two systems, then YouTube Studio's "Test & compare" (up to three thumbnails per video, judged on watch time share). Nothing was changed on the channel. How it was pulled: `yt-dlp --flat-playlist` lists a channel's videos with view counts (Big Think returns counts for only 31 of 400), a thumbnail is `https://i.ytimg.com/vi/<id>/maxresdefault.jpg` (the page links `mqdefault.jpg` from YouTube instead of storing images in this public repo), and 4x4 contact sheets made with PIL are how to look at many at once.
- `reports/year_review_2026_src/` (2026-12-31): 2026 results against the goals, where the money and the subscribers came from, and Igor's 2027 goals, as an editable Google Slides deck for the CT team (its link is in the ignored `data/deck_state.json` and in the memory note `project_year_review_2026_deck`). Run in order: `fetch_subscriptions.py` (every 2026 subscription with stats, one part per month, ~40 min, resumable) and `fetch_data.py` (Stripe, posts, blog views, YouTube, GSC, Ads) -> `analysis.py` (public `datapoints.json`, aggregates only, and the private `data/deck_numbers.json`) -> `cross_check.py` (independent recount of the source table; `cross_check.py tools` recounts the per-tool table) -> `data/build_deck.py [--dry | --rebuild] [--thumbs <dir>]`. A full `analysis.py` run re-reads the live dashboard snapshot (list size, rolling opens), which moves numbers on slides nobody asked to change: for the per-tool table alone use `analysis.py --tools-only`, which writes only that block into both output files. PRIVATE, in the ignored `data/` because this repo is public: `sponsor_terms.json` (each deal's rate, caps, sponsored posts, videos, episodes) and `build_deck.py` (every word of the deck, sponsor amounts, prospects). `deck_lib.py` is a reusable Slides API builder (boxes sized by their text, tables, bar, stacked-column and line charts drawn from shapes so they stay editable, overflow warnings before anything is sent, rebuild in place); it runs on the task bot's drive.file token (`task_google._service`), so the deck sits in Igor's My Drive, shared with nobody. `--rebuild` replaces every slide, so it is only for a deck nobody edited: Igor moved the 2027 goals slide by hand on 2027-01-01, and since then an update is `--only <slide ids>` (`Deck.update_slides`: the named slides are replaced where they stand in the live deck, the others and the slide order are left alone; the builder's own order was changed to match his). Later that day he cut the deck to 9 slides and gave the ones he kept short plain titles ("2026 goals and results", "MRR", "2027 goals"), so the builder no longer mirrors the deck: replace only a slide he names, read the live deck first, and title it his way (`title(..., short=True)`). To find which slides a change touches, build the deck object before and after and compare the requests per slide (`deck_lib.requests_by_slide`). Changes of 2027-01-01 (his instructions): opens per campaign on the 2026 results slide = November's 7 regular editions (103,737, so that goal reads as met; his third choice that day, after November and December together, 93,401, and December alone, 83,100; the goal's own rolling 90 days read 91,015, and the speaker notes carry all of them), an engaged-subscribers row (goal 200,000, result 206,437), the 310k goal on the 2027 slides, and the 2027 opens goal lowered from 200k to 150k. The builder reads the 2027 targets from `goals.py` and works out which 2026 goals passed from the numbers (`PASSED`, `MISSED`), so the summary, the title and the table order follow a changed result. Sponsorship estimate in the deck (Igor's method of that day; the dashboard's manual line still holds the Dec 29 figure and was not touched): per deal, rate x (newsletter total opens + blog views not from an email + podcast downloads + YouTube views), weekly cap then deal cap = $41.1k, of which $31.5k is not invoiced; blog views add about $30. Refresh when the invoices go out. Findings: revenue $106.7k (89% of the goal); MRR peaked at $6.0k in November and ended at $5.2k (December: 4 new plans, 11 cancelled); the study brought 70% of 381.5k sign-ups; readers per 100 sign-ups: organic tools 20, study 16, ads 11, and study and ad sign-ups are equally likely never to open (31 and 30 per 100, tools 22). Sign-ups per tool, paid and organic (his request of 2027-01-01, a table in place of the chart of sign-ups by month; `by_tool`, `signup_tool`, `is_paid` in `analysis.py`): Who Attracts You 267,961 (34 paid), Ultimate Personality Test 31,335 (4,605 paid), How Rational Are You, Really? 20,865 (9,786 paid, 47%), Philosophical Beliefs 10,199, Unique Traits 8,567 (1,760 paid), Intrinsic Values 4,357, Value of Your Time 2,280, Gender Continuum 1,286, then two tools fed by partner-branded pages (Artificial Intelligence Quiz 1,135, World's Biggest Problems Quiz 806), 78 other tools 5,964; in all 19,300 paid and 362,233 organic. 26,778 sign-ups name no sign-up tool: 17,816 are tool sign-ups uploaded before March 10, which recorded neither the tool nor the ad, so every tool's row starts on March 10 and about 3.4k ad sign-ups of January to March (the Nov 18 report's estimate) count as organic; the rest are Leaf batches, form and workshop lists, uploads, recommendations, the podcast. Rules: the tool is the first entry of the tools list from March 31, of the older field from March 10 to 31, and the tool named in the MailList Accelerator tag for a partner-branded page; a tool on a record from before March 10, on a Leaf batch or on a recommendation is a later visit and is not used; paid is read from the ad test itself (the bucket files a study sign-up that came from an ad under the study: 34 of them). Counting an ad at any later visit too would move paid from 19,300 to 19,422. Slides API facts found: `createParagraphBullets` resets the paragraph's `spacingMode` to COLLAPSE_LISTS (the space between list items disappears) and indents the text 0.5 in, so style the paragraph AFTER creating the bullets; a bullet is drawn about 0.55 em left of `indentFirstLine`; a table row cannot be shorter than its text plus insets (0.43 in at 14 pt, 0.40 at 12 pt), so a list of twelve rows goes into two tables side by side; `presentations.pages.getThumbnail` is how to look at a deck from here (no `pdftoppm` on this Mac).
- `reports/engaged_readers_2027-01-01_src/` (2027-01-01): Igor's question, engaged readers in January against December 2026 (his definition: opens at least one of every four emails and has been subscribed for two months or more). `rules.py` = the segment rules, `counts.json` = every count read, `answer.py` = the arithmetic (tests: `tests/test_engaged_readers.py`). Result: January 147k to 150k (up to about 154k allowing for records deleted since), December 188.7k (beehiiv's own 31-day open-rate counter: 188,767). But readers who opened two or more editions FELL 8% (140.8k to 129.4k): the rise is 59k people who opened exactly one of December's four whole-list emails. The definition depends on how many emails each person is sent, and that changed (January: One Helpful Idea and most articles to an engaged segment of 221k to 244k; December: One Helpful Idea to about 150k, every article to the whole 646k), so quote both halves. Method worth reusing: beehiiv still holds per-post opens and sends a year back (`post_email_event('post_<id>') = 'opened'` or `= 'sent'`; 'sent' includes openers; 97.5% of January 2026's opens were still traceable, the rest are deleted records); a measure takes ONE post, so "opened k of n" is built from sets (opened any, minus "opened only this one" per post) and "was sent at least k of n" as OR groups joined by AND (`rules.at_least`); `open_rate(within: '31 days', sendable_type: 'post') >= 25` and `unique_opens(within: ..., sendable_type: 'post') >= n` count a trailing window (from now only, so no past month). Other definitions counted the same day for his follow-up (which definition to report; `other_definitions` in `counts.json`): opened at least one email in 90 days, subscribed two months or more = 242k at the end of January against 346k at the end of December (+43%, about 54% of the list both times, the list itself grew 48%); the former goal's own rule (all-time open rate 40%+, active; target 200,000) = 113,337 on 2026-05-26, the first record, against 116,824 now. The dashboard's engaged-readers figure of that morning (133,383) was stale: its segment "Engaged Reades - Open > 40%" is paused in beehiiv and was last calculated on 2026-11-05. Second follow-up that day (`follow_up_definitions` in `counts.json`): Igor objected that one open in 90 days is not engagement and proposed "an open rate of 20% or more over 30 days". That rule gives 152k to 156k in January against 192.9k in December (+23% to +27%), but a third of December's count opened exactly one email (7 to 10% in January), because the bar is lower for people who are sent fewer emails. Two rules a single open cannot meet: two or more opens in 60 days = 182.6k against 218.6k (a native beehiiv filter, `unique_opens(within: '60 days', sendable_type: 'post') >= 2`), and opened in each of the last two months = 147.9k against 177.0k; both +17% to +20%. Trap met on the way: counting a month by its six widest sends ran 9.8k low for January's two-month figure (One Helpful Idea sends left out), so use every send of the month whenever it fits the 20 conditions. CHOSEN the same day (Igor: "Let's go with 'Two or more opens in the past 60 days'"): the live segment "Engaged subscribers: 2+ opens in 60 days" (dynamic, created through the connector; beehiiv stores '60 days' as '2 months') counted 206,437 current subscribers, which he set against a 2026 goal of 200,000 (that target was written for the old 40% rule, which reads 116,824: say so when the 103% is quoted) and made the base of the 2027 goal: result + 50%, rounded to the nearest 10,000 = 310,000 (`answer.next_year_goal`; `chosen_definition` in `counts.json`). The count rises with the number of emails sent to the whole list, so read it beside opens per campaign.
- March 2026 audience survey: the formatted report's tiiny.host links are dead (checked 2026-11-19); the raw CSV on Drive, GT program 35224 and the other live sources are in the memory note `reference_audience_survey_2026_03`.
- Reference docs: `GOALS.md`, `GA4_EVENTS.md`, `GUIDEDTRACK.md`, `CT_TOOLS.md`, `DEPLOY.md`.

## Advisor memory (advisor_memory/)
- The repo is PUBLIC (kept public so the 5-minute reply cron stays within free Actions minutes),
  so memory is Fernet-encrypted at rest: `conversations/<date>_<session8>.md.enc` (one per Claude
  Code session), `durable.md.enc` (facts, preferences, corrections), `knowledge/*.md.enc`
  (audience research, communication guidelines). Key: `ADVISOR_MEMORY_KEY` in `.env` and as a
  GitHub secret; both must match. `python advisor_memory.py show` prints durable memory + the last
  14 days of digests only, and does NOT load `.env` (export the key first); with no argument it
  prints a fresh random key. To search older digests, `load_dotenv(".env")` then
  `read_encrypted()` each `*.enc` (write plaintext to the scratchpad only, then delete it).
- Session digests are produced by `.claude/on-stop.sh`, registered as Stop + SessionEnd hooks in TWO places: the master
  folder's `.claude/settings.json` (where Igor starts Claude Code) and this repo's `.claude/settings.local.json` (a session
  started here). Claude Code snapshots hooks at startup, so hook edits apply from the next session. A master-folder session
  is digested ONLY when it worked on Clearer Thinking: a tool call named a path under `clearer-thinking/` (now `work/clearer-thinking/`, which still matches) or ran one of this
  repo's skills (`touches_clearer_thinking`; Igor's choice 2026-12-14, so Positly and personal sessions stay out). Known gap:
  a CT session that only used connectors (beehiiv, Gmail) and touched no file is skipped. Sessions started in this repo are
  always digested. Catch-up manually with `python advisor_conversations.py --sweep`.
- Never commit plaintext memory, subscriber CSVs (`reports/*.csv` is gitignored) or anything
  with personal data.

## Hooks and git
- `.claude/on-stop.sh` runs auto-commit + push (`auto-push.sh`) on every turn, then the digest in
  the background, for every session started in the master folder or here. Both scripts find the repo from their own
  location. Keep hook commands quoted: an unquoted path with spaces silently broke the hook from May to Aug 2026.
- Bot commits from CI (`snapshot: ...`) land on main every 30 min: always
  `git pull --rebase --autostash origin main` before pushing. `advisor_memory.git_commit_and_push`
  does this and waits for `index.lock`.
- Scheduled workflows run only from `main`, so advisor changes must land on `main` to take effect.
- `context_saves/` (written by the global CLAUDE.md `save` command) is gitignored: the repo is public
  and `auto-push.sh` does `git add -A`, so it must never be committed.

## Data gotchas
- beehiiv `created` = date the record entered beehiiv; bulk imports (utm_channel "import",
  ~200k in Aug 2026, ~350k Sep-Oct 2025) are excluded from "new subscribers". Cursor-paginate
  (offset paging caps at 10k). Genuine sign-ups run ~300-500/day.
- GA4 event names do not mean what they say: see `GA4_EVENTS.md`. "Tools finished" = Submitted Email.
- GA4 Data API outages happen (2026-11-13: 504/502/429 for anything beyond a trivial query, from CI too, property quota
  untouched). `fetch_snapshot._safe` keeps the run GREEN and writes `{"error": ...}` blocks, so the dashboard's GA4 cards go
  empty behind a successful run: check `periods.30d.current.ga4.error` in the live snapshot.json before trusting it or
  diagnosing a tracking break. The REST transport fails the same way; waiting is the only fix. Those error blocks also
  killed the Next prerender (`.forEach is not a function`) and with it every Vercel deploy for six hours, so `app/page.tsx`
  now runs the file through `lib/normalize.ts` (empty values of the right shape + `snapshot.errors` for the red banner);
  any new snapshot block must be added to `normalizeSlice` or an outage can break the build again.
- Key-event volume is a traffic signal, not a tracking signal: it moves 10x when ad or partner campaigns
  (`/p/<partner>/` pages) start or stop. Only "an event stopped entirely" indicates breakage. The UPT has
  fired no `Viewed Privacy Policy` since Sep 2025 (intentional, Igor 2026-10-01). GA4 recorded NOTHING on
  the UPT pages Jul 22 - Aug 10 2026 (through the X/Twitter wave) while its sign-ups kept reaching beehiiv:
  treat UPT GA4 numbers for that window as missing, not low.
- IMPORTANT: GA4 channel data is wrong on EVERY programs.* tool page (verified in headless Chrome 2026-11-18/19 on the UPT,
  the Rationality test and Who Attracts You). On a first visit the GuidedTrack embed redirects the tab to
  `guidedtrack.com/programs/<key>/embed/auth` and back (`?__gt_embed=...`, ~1 s) BEFORE the first GA4 hit, which then carries
  `dr=https://www.guidedtrack.com/`; that host is an unwanted referral, so untagged visits (Google organic, X, other sites)
  land in Direct. Oct 19 - Nov 15: 88% of tool sessions were Direct (42% on www) and GA4 showed ~4,800 Organic Search
  sessions on programs.* against 15,146 GSC clicks. utm and gclid parameters survive the round trip, so tagged sources
  are fine. Not fixed yet (fix: save `document.referrer` to sessionStorage before the embed loads, hand it to GA4 as
  `page_referrer`). Never read organic, social or referral volume for a tool from GA4; use GSC clicks. The UPT is worse:
  since the 2026-07-21 intro page it sends nothing at all until Start is clicked, so non-starters are invisible.
- GSC totals: a page filter combined with a device, country or query dimension silently drops clicks from anonymized
  queries (UPT, Oct 19 - Nov 15: 3,888 with a dimension vs the true 5,013 with none or `date` only). Take page totals
  with no dimension; exact-query totals are unaffected.
- Tools have created beehiiv subscribers through the API (`utm_channel=api`) only since 2026-03-09.
- beehiiv holds no subscriber names: the `First Name` / `Last Name` custom fields were filled on 1 of 678,559 active records
  (2026-11-25), so a person can only be identified by the email address. A full walk of every active subscription takes ~35 min
  when two cursors run at once (`order_by=created` asc and desc, `status=active`, stop when the two frontiers cross strictly,
  dedupe by id): 678,559 rows against 678,561 in the publication stats.
- beehiiv list cursors can be forged (verified 2026-11-27): `next_cursor` is unpadded urlsafe base64 of
  `{"value":"<ISO time with microseconds>Z","type":"time"}`, so a `created desc` walk can start at any timestamp and several
  walkers can cover date segments at once: 62k records with custom fields + stats took 5 min (10 threads behind ONE shared
  0.45 s throttle, about 2.2 requests a second, no 429s) against ~45 min serial. Dedupe by id at the segment edges.
- Where a beehiiv subscriber came from (verified on all 381k 2026 records, 2026-11-18): the custom fields `Tools Tried (Pipe-Separated)`
  and `UTM Media (Comma-Separated)` list every visit in order, so the FIRST entry is the sign-up visit (later `cpc` or study entries
  are an existing reader coming back); skip empty leading entries (`|Tool`, `,cpc` bug, Sep 13 - Oct 8). They only describe the sign-up
  for records created after the tools began writing them: UTM media 2026-03-27 15:00 UTC, tools list 2026-03-31 10:00 UTC (Mar 10-31
  records carry `Tools Tried (DEPRECATED)` instead; Jan 1 - Mar 9 batch uploads carry nothing). Ads = first medium `cpc` (Google and Meta
  both use it); MailList Accelerator sign-ups have only `MLA Tags` (their /p/ pages are 98% google/cpc). `status` "invalid" and "pending"
  records are NOT subscribers: drop them and the walk equals the connector's `get_subscriber_growth` "subscribed" on every day (it takes
  92 days per call), while `beehiiv_new_subs_cache` keeps them and so reads 3-5% high. beehiiv relabels addresses that turn invalid as
  `utm_channel=import`. The 2026-01-01 01:15 UTC upload (2.8k) is December sign-ups. GA4 reports over many months time out: query one
  month per request.
- beehiiv has NO record of deleted subscribers (gone from the API and every report), and its history is rewritten as records change.
  The connector's `get_subscriber_history` (weekly buckets beyond 92 days; each entry = list size at the START of that day) equals
  cumulative subscribed minus unsubscribed to within ~10 a week, so it cannot reveal deletions by itself. The only independent record of
  past list size is git history of `frontend/public/snapshot.json` (`snapshots.total_subscribers`, since 2026-05-26): it runs a steady
  ~500 BELOW what beehiiv now says for those days (shrinking to 0 near today; resubscribers get their old unsubscribe erased), with no
  step that a bulk deletion would leave. "Unsubscribed" counts every exit to inactive (clicks, manual, automations), not only clicks.
- The Who Attracts You study (`/who_attracts_you_study.html`) has been the dominant sign-up source since Aug 2026: three viral
  waves (Aug 4-10 12.6k, Sep 7-18 ~25k, Oct 21-23 32k sign-ups) arriving via the API as `utm_source=direct`, so the new-subs
  cache counts them as genuine; its tail was still 200-300/day in early Nov. Organic tool sign-ups run ~220-280/day and
  unsubscribes ~1.5-2% of the list per month, so the no-event net is slightly negative (memory note
  `project_net_subscribers_steady_state_2026_11`). The Mar 23-26 2026 spike was the Unique Traits Test launch (4.6k sign-ups in four days);
  the Google Ads burst ran Mar 21 - Apr 17 (5.7k tagged ad sign-ups in April); Jan-Feb sign-ups were batch uploads. The Aug 3-14 wave also
  lifted OTHER tools by ~3.4k sign-ups (UPT, Unique Traits) whose first tool was not the study; the Sep and Oct waves did not.
- On-site promotions (floating buttons, Product Grid, in-tool CTAs) must be counted from the page URL, never from session
  dimensions: a GA4 session keeps its FIRST campaign, so a utm link clicked mid-visit is credited to the original source
  (website button: 555 sessions by `sessionManualCampaignName` vs 1,343 users by `pageLocation` CONTAINS `utm_campaign=`).
  `pagePathPlusQueryString` strips utm params (`pageLocation` keeps them); `linkUrl` on `click` events is cut at 100 characters
  (the tools button's campaign arrives as `tools_float`); page views with `sessionSource` = "(not set)" are scanners/bots
  (0.2% engaged) and inflate tagged-link counts; a request allows 9 dimensions INCLUDING those used only in filters.
  `plus_sign_up` fires on /typ-ct-ambassador (the CT+ thank-you page) and is the only purchase event with a real session.
- Never judge a Google Ads campaign on its own conversion count: Ads "Submitted Email" runs ~1.7-1.9x the new beehiiv
  records, and Performance Max buys brand searches ("clearer thinking ...") whenever a viral wave lifts brand demand, which
  made cost per email look halved in Oct 2026 while the real cost stayed ~$3 per new subscriber. Split brand vs non-brand
  with `campaign_search_term_view` (has cost) and count the beehiiv utm cohort (memory note
  `reference_ads_conversions_vs_beehiiv_subscribers`). Ads books conversions on the click date, so recent days read low.
  Judge the cohort's open rate against organic tool sign-ups of the SAME sign-up days (new subscribers open their first
  emails less than older ones): level until the Nov 9, 2026 brand negatives, about 7 points lower in the first emails after.
- Worldwide targeting on a Maximize Conversions campaign becomes an India Display campaign: `[PMAX] Rationality Test`, Mar 27 - Apr 17,
  2026, spent $1,158 of $1,161 outside the 8 core countries (India 92% of emails, 93% Display + YouTube) at $0.21 per new subscriber,
  and that cohort opens 12.6% vs 30% for organic sign-ups of the same weeks (real people, 5% invalid, they just never engage or
  leave). New countries belong in a SEPARATE campaign with its own budget and `utm_campaign` tag: beehiiv stores no country, so the
  tag is the only way to judge a geography (memory note `project_ads_worldwide_targeting_2026_11`; Igor's rule since 2026-11-27:
  ads should reach only people who never heard of CT: 11 brand negatives and two site-visitor audience exclusions are on the live
  campaign, and he chose not to open new countries for now). A PMax campaign accepts negative USER_LIST campaign criteria.
- GA4 attributes Google Ads (auto-tagged) sessions to the Ads CAMPAIGN NAME (e.g. `[PMAX] Rationality Test`),
  not to the `utm_campaign` in the final URL; filtering GA4 on the utm value shows ~1% of the real sessions.
- GSC reports only against CANONICAL urls, and several CT_TOOLS.md links are the pre-redirect form.
  The Ultimate Personality Test is `programs.clearerthinking.org/personality-test.html`; the listed
  `personality.html` 301s for humans but returns ~0 impressions in GSC, silently, with no hint you are
  querying the wrong page. Confirm a page's url from a GSC `page` breakdown before filtering on it.
- GSC retains 16 months. `sc-domain:clearerthinking.org` covers the `programs.` subdomain too.
- Oct 2025 - Mar 2026 is a poisoned window for any CTR/impression comparison: desktop impressions for
  "personality test" went 256k -> 4.12M with CTR collapsing to 0.06% while mobile was untouched (a Google
  SERP artifact, not anything CT did). Position was unaffected. Undiagnosed; worth its own look.
- Scraping www.clearerthinking.org (Wix), verified 2026-09-16: metadata is front-loaded ONLY for a
  Googlebot UA; to any other client `<title>` sits ~127KB in, so read until the head is complete, never
  a fixed prefix. Wix 429s hard on bursts and the penalty outlives them (4 workers + 0.5s is safe).
  Sitemap `<loc>` values are XML-escaped (`&apos;`), so unescape or you emit 404 links. Article BODY
  links are server-rendered and crawlable, but the /blog and /clearer-thinking-tools galleries are not:
  they expose 3 and 0 links respectively in raw HTML, which is the real cause of CT's indexing backlog.
- Gmail drafts with a link go through `gmail_draft.py`, never the claude.ai Gmail connector (Igor, 2026-12-26: "drop the
  Google redirect address for every email you draft"). Measured that day: the connector's `create_draft` and `update_draft`
  store every address as `https://www.google.com/url?q=<address>&source=gmail&ust=<write time + 24 h>&sa=E` (as the visible
  text with a plain `body`, as the `href` with `htmlBody`, even for a bare address), an unsigned redirect that opens Google's
  "Redirect Notice". The tool uses the shared token below, reads the draft back in raw form and exits 1 if a typed link is
  missing or a redirect appeared; `--check <draft id>` audits any existing draft; `--reply-to <message id>` writes inside a
  conversation; it never sends. The task runner's guard treats it as outward (`KNOWN_CHANGERS`). Bot drafts
  (`task_actions.create_gmail_draft`, which the tool reuses) were never affected.
- Gmail: SMTP app passwords are blocked from GitHub Actions; send and read through the Gmail API
  with the shared Google token (`secrets/ga4-token.json`, scopes incl. gmail.send/modify).
  IMPORTANT: mail sent from Igor's address to itself is filed under Sent ONLY (no INBOX, no UNREAD), so
  he never sees it arrive. Every report this repo sends behaves that way; pass `to_inbox=True` to
  `email_transport.send_email` (as the site check does) for anything he must notice.
  To add scopes: edit SCOPES in `auth_ga4.py`, re-run it, then `gh secret set GOOGLE_TOKEN_JSON`.
  As of 2026-10-02 SCOPES lists `documents` but the token was never re-minted with it, so Google Docs
  cannot be edited in place: the Drive connector can only CREATE a doc (upload HTML with
  `contentMimeType: text/html`), so finish all review rounds before creating one. The shared token has no Drive
  scope at all (checked 2026-10-02), so docs cannot be created from Python either; only the connector works.
  `secrets/slides-token.json` is a separate Slides-only token (presentations scope, same OAuth
  client) for editing Igor's Google Slides decks in place via the Slides API `replaceAllText`;
  the Slides API was enabled on the GCP project in Sep 2026. Keep it out of the CI secret.
- CI credentials: `secrets_loader.materialize_ci_secrets()` writes the OAuth blobs GitHub
  Actions passes as env vars to `secrets/`. Five older scripts still carry their own copy of
  this helper; prefer the shared one in new code.
- IMPORTANT: every Claude call goes through `advisor_memory.claude_text` / `run_claude_code`.
  The default backend is headless Claude Code (`claude -p`) on Igor's subscription, NOT the
  Anthropic API: an empty credit balance silently killed the letter and 11 days of session
  digests (2026-08-31 to 09-11). CI needs the `CLAUDE_CODE_OAUTH_TOKEN` secret (`claude
  setup-token`, an interactive browser login only Igor can do; `bash bots/set_claude_token.sh` mints,
  tests and saves it, since hand-pasted tokens failed twice with 401s). The secret was missing until
  2026-10-08, so the letters of Sep 18 to Oct 2 went out empty ("Not logged in") behind green runs:
  check `gh secret list` and the run LOG, never the run status, before calling the advisor
  healthy. The reply handler fails the same way (it logs the error and still exits 0); locally the CLI's own
  login is used (binary via CLAUDE_BIN, CLAUDE_CODE_EXECPATH, PATH or the VS Code extension
  bundle). `ADVISOR_BACKEND=api` opts back into the SDK. The CLI runs with no settings files,
  no MCP connectors (their schemas cost ~80k tokens per call) and no session persistence, so
  it never triggers this project's hooks. Model: `advisor_model()` (ADVISOR_MODEL or
  ANTHROPIC_MODEL env, default claude-opus-5; `.env` sets claude-opus-4-7 locally), with
  `ADVISOR_FALLBACK_MODEL` (default claude-sonnet-5) only when the primary is overloaded.

## GuidedTrack tooling
- Credentials: `GUIDED_TRACK_USERNAME` / `GUIDED_TRACK_PASSWORD` in `.env` (verified 2026-09-11). The
  `guidedtrack-builder` skill drives `~/bin/gt` (needs `jq`); ALWAYS set `GT_ENV=production` or it
  targets localhost. Creds can be piped on stdin: email, password, then `production` for push
  (pull needs no confirmation line).
- Staging folder is `~/guidedtrack/` (filename = exact program name, no extension); `guidedtrack/*.gt`
  in this repo is a second copy of the same source. Both drift because Igor edits programs in the GT
  web editor after pushing (4 of 5 staged programs were behind live on 2026-09-11), so ALWAYS
  `gt pull` and diff before any push, or the push overwrites live edits.
- "UPT - SEO Experiment" (id 31723, `a9ytpna`) is ANSWERED, do not re-run it for SEO: 3,443 Positly runs
  over two waves genuinely produced clicks (+0.82 GSC clicks per run) but moved ranking zero at every lag,
  and at 0.055% of impressions it never could. Its value is the 2,948 cold first impressions (58% positive,
  18% "like every other personality test"). `seo_experiment_analysis.py` + report in `reports/`.
- Igor's GT account lists 241 programs (`GET /programs.json?page=N`, 50 per page) but only 42 of the 135
  program keys embedded on live programs.* pages (the `id` of the `.guidedtrack` div); the rest belong to other
  authors. `GET /programs/{key}/embed` (no auth) CREATES a real unfinished run and returns run_id + access_key;
  `/runs/{id}/contents` then returns the compiled program. Audit of links to personality.html (2026-10-21):
  `~/Downloads/ct_links_to_personality_html_2026-10-21.csv`, 18 web pages, none on programs.* static HTML.
- Run data: `GET /programs/{id}/exports?export_format=csv` returns all non-test runs incl.
  unfinished ones; `GET /programs/{id}/runs.json?page=N` is 25 per page (`per_page`/`limit` are
  ignored, iterate until empty) and includes test runs.
- Big exports STREAM oldest-first with no paging or date filter (the UPT main export is 5,199 columns at ~18 KB a row,
  ~3.4 GB): keep only the wanted columns while streaming, strip NUL bytes from each line before `csv.reader` (a 2015
  Rationality row has one), and use an hour-long read timeout (the server stalled mid-stream for 15+ minutes). Subprogram
  variables (e.g. `seenReportPage1..8`) land in the parent program's export. A program you do not own can still be read:
  `GET /programs/{key}/embed` (creates a real unfinished run) then `GET /runs/{id}/contents` with
  `X-GuidedTrack-Access-Key` returns the compiled run with every subprogram (memory note
  `reference_guidedtrack_exports_and_compiled_runs` has the program ids of the UPT, Unique Traits and Rationality families).
- GT runtime facts verified 2026-09-14 (the skill guide gets some wrong): `0` and `""` are TRUTHY,
  only undefined is falsy, so test flags with `*if: flag = 1` (the Career Navigation Survey's
  `*if: changingCareer` gate never worked for this reason). `text.find` returns the 1-based position
  of the FIRST match only, or empty; an `*if` condition must test a VARIABLE, not a method call
  (`*if: text.find(" ")` silently never fires), so assign first, then test. Both cost real sign-ups
  in the workshop form (see `workshop_signup_validation_check.py`, which re-tests it live). A visible line starting `*Word:*` is parsed as a keyword. `*page` forces a page break,
  so a page's `*html <style>` must sit INSIDE the `*page`. `{var}` is not interpolated inside
  `<style>`; `<img>` is stripped but CSS `background-image` works. GT's `.program_container h1/p/.btn`
  rules beat bare classes: prefix selectors with `.program_container` (+ `!important` on headings).
- GT back arrow and revisits (verified live 2026-11-11, Unstuck): the arrow does NOT cancel a running `*countdown`; when the
  orphan runs out GT jumps to the page after it from wherever the person is, so no countdown page may offer the arrow. Per-question
  `*back: no` removes the arrow from the NEXT page, but GT stores it under the page's first content node and looks it up under its
  restart node: it only works on a page that starts with content (prefix an invisible `*html` div). A page revisited by the arrow, a
  reload or a return visit restarts at its first `*if`/`*program`/`*for`/`*service` node (or first content) and re-runs from
  there; guard one-time effects with a flag set before that point. In `*error`, `it` is `{text: <parsed body>, code: <HTTP
  status>, ...}`; printing it dumps the association. Reading a missing association key is a runtime error.
- GT facts verified 2026-11-18: upload an image with `POST /programs/{key}/images` (basic auth, multipart field `file`), which returns `{"url": "https://images.guidedtrack.com/..."}`. `gt pull` needs `-o`; `gt push` pushes EVERY file in the current folder, so push from a folder holding only the programs to change; right after a push the editor page can serve the old source for a few seconds (re-pull before calling it failed). `GET /programs/{key}/embed` WITH basic auth reuses the account's existing run of that program instead of creating one; `/runs/{id}/contents` returns `{"job": n}` until the build finishes, and the compiled JSON is keyed by subprogram name, which shows which program holds a string.
- GT facts verified 2026-11-10 (Unstuck build): `*service` inside `*click` does not compile (the error names only the
  `*component` line); make the click `*goto` a label that holds the service. `{var}` is NOT filled in inside an `*html`
  block that also contains `<style>`: use two blocks. `*audio` swaps the URL's extension and requests only `.mp3` and
  `.ogg`; with `*start: yes` it plays by itself even when the player is hidden with CSS. `*countdown` accepts a duration
  variable. `*other` adds a Next button to a choice question. Scriptable with basic auth: new program `POST /programs`
  `{"name":...}`; allowed embed page `POST /programs/{id}/pages` `{"page":{"url":...}}`; a service = the settings form
  (`GET /programs/{id}/services/new` for the CSRF token with a cookie jar, then `POST /programs/{id}/services` with
  `service[name|url]` and `service[headers_attributes][0][key|value]`). GT can stall for minutes: give every curl `-m`.
- Headless testing of GT runs: Playwright with `channel: 'chrome'` works (plain headless Chrome
  screenshots render blank); such runs are real runs, not test runs. Scripts from the 2026-09-14
  session live in the scratchpad only; rebuild from `guidedtrack/` notes if needed.
- Career workshop (held 2026-09-30): program "Career Change Workshop Sign-up" (id 38791, run URL
  https://www.guidedtrack.com/programs/gg4qpas/run, `?src=` tracks the channel) is since 2026-10-01 a
  RECORDING page (YouTube nlGCK76aEKk + Overcome course CTA); the sign-up flow lives in git history.
  Published at https://programs.clearerthinking.org/career-workshop/ via the team repo
  `willfind/clearer-thinking-programs-static` (clone at `../programs-static`; one YAML per program in
  `src/data/programs/`, Vercel deploys `main`; work on `purpose/YYYY-MM-DD/desc` branches and never
  push `main` from an agent). GT embed "allowed pages" API: `GET/POST /programs/{id}/pages`.

## Working conventions
- Any request for copy or wording goes through the `ct-writer` skill first (Igor, 2026-11-27), including wording
  produced inside another skill.
- Igor's rules: no em dashes anywhere in prose; always ground audience claims in the survey and
  buyer data (see the knowledge base); keep CT+ / paid framing aligned with the mission.
- Articles written from a talk: every claim must trace to the speaker, the slides or the cited paper
  (the paper wins over the slide), with each data point linked under the slide's citation label. Then
  run the `newsletter-source-reviewer` agent (`.claude/agents/`) and deliver a Google Doc for the team.
- Reports go to `reports/` (HTML, with a timestamp subtitle); scratch work stays out of the root.
- After substantial work, refresh this file (keep it under ~200 lines).
