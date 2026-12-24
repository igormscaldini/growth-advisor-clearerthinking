# unstuck-suggest-api

Tiny serverless proxy (Vercel project `unstuck-suggest-api`) behind the "Suggest with AI" button
of Unstuck, the procrastination tool. It holds `OPENAI_API_KEY` server-side and answers
`POST /api/suggest` with `{ "task": "...", "previousActions": [...], "clientId": "..." }`, returning
`{ "suggestion": "...", "tooBroad": true|false }`.

## Who can call it

| Caller | How it authenticates | Rate-limited as |
|---|---|---|
| GuidedTrack version (program "Unstuck", page `/unstuck/` on programs.clearerthinking.org) | The GT service `unstuckSuggest` adds `X-Unstuck-Key` on GuidedTrack's server; it must equal the env var `UNSTUCK_GT_KEY`. The value never reaches a browser. | each run, by the `clientId` the program sends |
| Web prototype on GitHub Pages | `X-Proto-Token`, which sits in the page source and is therefore public | each IP address |

The web token works only while `UNSTUCK_WEB_TOKEN` is set on Vercel. GuidedTrack also still sends
`X-Proto-Token`, so it kept working before the key existed; once `UNSTUCK_GT_KEY` is set it no
longer needs it. With neither variable set, every call is refused.

## Safeguards against running up the OpenAI bill

- Limits, all overridable by env var: per person `LIMIT_PER_CLIENT_PER_MINUTE` (6) and
  `LIMIT_PER_CLIENT_PER_DAY` (30); everyone together `LIMIT_GLOBAL_PER_MINUTE` (30) and
  `LIMIT_GLOBAL_PER_DAY` (300). Only requests that would reach OpenAI count; days are UTC.
- They are kept in memory, per warm Vercel instance, so they reset when the instance is recycled
  and are not shared between instances. A visitor can also forge the `clientId` GuidedTrack
  relays. The real ceiling is therefore the monthly budget of the OpenAI project that owns the
  key (see `rollout.sh`, step 5).
- `AI_ENABLED=0` switches the endpoint off for everyone (503).
- Replies longer than 400 characters are discarded, so the endpoint is useless as a free
  general-purpose chatbot. Only the 8 most recent completed steps are sent to OpenAI.
- Browsers may call it only from the GitHub Pages site or localhost (CORS). GuidedTrack's relay
  forwards only `POST /api/suggest`.

The GuidedTrack program adds its own per-person daily cap and a kill switch (`aiEnabled`), see
`guidedtrack/Unstuck.gt`.

## Model

OpenAI Chat Completions (`gpt-4.1-mini` by default; set `OPENAI_MODEL` on Vercel to change it,
no code change needed). Switched from Google Gemini on 2026-11-30. Testers should know their task
text goes to OpenAI. A 500/502/503 is retried once (`OPENAI_RETRY_DELAY_MS`, default 700); a 429
(limit or budget reached) is not.

## Tests and deploy

- Tests: `npm test` (Node's built-in runner; OpenAI is mocked).
- First switch to this version, or any time the variables need resetting: `bash rollout.sh`
  (`--keep-web` keeps the web prototype's AI). It runs the tests, sets the variables, deploys
  and checks the live endpoint without calling OpenAI. It stops first if `OPENAI_API_KEY` is
  not on Vercel yet.
- Plain redeploy after a code change: `npx -y vercel@51 --prod` from this folder.
- `.env.gt-key` (gitignored) holds `UNSTUCK_GT_KEY`; the same value is in the GT service settings
  (program 39188, Settings > Services > unstuckSuggest > header X-Unstuck-Key).

## Scoreboard and email reminders (added 2026-12-01)

**2026-12-24: the scoreboard was removed from the Unstuck page and from the GuidedTrack program (Igor's request).** Its server code, tests and stored data are still here, unused. Nobody can `join` anymore; the page calls `GET /api/board` once per page load only to read which features are on (the reminders flag), and GuidedTrack posts `progress` only for people who asked for reminder emails. What follows describes the server as it still is.

The same Vercel project also serves Unstuck's community features. Storage is Upstash Redis (free plan,
resource `unstuck-board` on Igor's personal Vercel account; env `KV_REST_API_URL` / `KV_REST_API_TOKEN`).

| Endpoint | Who calls it | What it does |
|---|---|---|
| `GET /api/board[?test=1]` | the Unstuck page (`unstuck/assets/host/community.js`), once a minute | Today (resets at midnight New York time) and History (all-time) top 50, counts, reset time, which features are on. Cached 60 s at the edge. |
| `POST /api/board` | GuidedTrack (service `unstuckSuggest`, key checked) | `join` (nickname), `progress` (a finished round = 10 minutes, deduplicated by round id), `leave` |
| `POST /api/remind` | GuidedTrack | `status`, `subscribe` (sends a confirmation email), `stop` |
| `GET/POST /api/remind?confirm=` / `?stop=` | links in emails | a page with a button; only the button (POST) acts, because mail scanners open every link |
| `GET /api/remind?cron=1` | Vercel Cron, daily 13:00 UTC (`vercel.json`) | emails yesterday's progress to subscribers who finished at least one round that New York day |
| `POST /api/admin` | Igor (header `X-Admin-Key`) | `ban` / `unban` a nickname |

Rules worth knowing:
- A list shows names only once 3 people are on it (`BOARD_MIN`). Minutes count from the moment someone joins
  (plus today's earlier rounds); leaving removes them from both lists.
- Nicknames: `lib/guard.js` (2 to 20 letters or numbers; profanity in six languages, spaced or leetspeak
  spellings, contact details, links and reserved names are refused; look-alikes count as taken).
- `?fast=1` runs use a separate test space (`u:test:*` keys), so testing never touches the real board.
- Every Redis operation is one Lua script, so a finished round costs one command. Free-plan limits: Upstash
  500k commands a month, Vercel Hobby 1M requests a month. If either runs out, the board and bell icons hide
  themselves and the tool keeps working.

### Email reminders: setup Igor still has to do
Reminders stay off (the bell icon is hidden) until these three variables exist on Vercel:
1. Create a free account at resend.com, add the domain `mail.clearerthinking.org` (Domains > Add), and send
   the DNS records it lists to whoever manages clearerthinking.org's DNS. Wait for "Verified".
2. In Resend, API Keys > Create (sending access) and copy the key.
3. From this folder: `npx -y vercel@51 env add RESEND_API_KEY production` (paste the key), then
   `printf 'Unstuck <unstuck@mail.clearerthinking.org>' | npx -y vercel@51 env add REMIND_FROM production`,
   then `npx -y vercel@51 --prod`.
Resend's free plan sends 100 emails a day; `REMIND_DAILY_CAP` (default 95) keeps under it. Raise both with the
$20 plan (50,000 a month) when needed. The newsletter checkbox adds confirmed addresses to beehiiv
(`BEEHIIV_API_KEY`, `BEEHIIV_PUBLICATION_ID`) with `utm_source=unstuck`.

### Removing someone from the scoreboard
```
KEY=$(sed -n 's/^BOARD_ADMIN_KEY=//p' .env.board-admin)
curl -s -X POST https://unstuck-suggest-api.vercel.app/api/admin -H "X-Admin-Key: $KEY" \
  -H 'Content-Type: application/json' -d '{"action":"ban","nickname":"The Nickname"}'
```
