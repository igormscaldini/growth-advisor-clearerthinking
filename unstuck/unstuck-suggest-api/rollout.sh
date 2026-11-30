#!/usr/bin/env bash
# Switches the Unstuck AI proxy (Vercel project unstuck-suggest-api) to the safeguarded version.
# It changes production, so Igor runs it himself, once, from a terminal:
#
#   bash unstuck/unstuck-suggest-api/rollout.sh             # AI only through GuidedTrack (recommended)
#   bash unstuck/unstuck-suggest-api/rollout.sh --keep-web  # also keep AI in the GitHub Pages prototype
#
# What it does:
#   0. stops if OPENAI_API_KEY is not on Vercel yet (add it first, see the README);
#   1. runs the proxy's tests;
#   2. sets UNSTUCK_GT_KEY on Vercel from .env.gt-key next to this script (gitignored; the same
#      value the GuidedTrack service "unstuckSuggest" already sends as X-Unstuck-Key);
#   3. sets or removes UNSTUCK_WEB_TOKEN (the web prototype's token, public in its page source);
#   4. removes the unused ANTHROPIC_API_KEY and GEMINI_API_KEY;
#   5. deploys, then checks the live endpoint with requests that never reach OpenAI.
# Safe to run again. The hard ceiling on spend is the OpenAI project's budget (printed at the end).
set -euo pipefail
cd "$(dirname "$0")"

KEEP_WEB=0
[ "${1:-}" = "--keep-web" ] && KEEP_WEB=1
VERCEL="npx -y vercel@51"
BASE=https://unstuck-suggest-api.vercel.app

[ -f .vercel/project.json ] || { echo "Not linked to the Vercel project (.vercel/project.json missing)." >&2; exit 1; }
[ -f .env.gt-key ] || { echo "Missing .env.gt-key (a line UNSTUCK_GT_KEY=...) next to this script." >&2; exit 1; }
GT_KEY=$(sed -n 's/^UNSTUCK_GT_KEY=//p' .env.gt-key)
[ "${#GT_KEY}" -ge 32 ] || { echo "UNSTUCK_GT_KEY in .env.gt-key looks wrong (too short)." >&2; exit 1; }
WEB_TOKEN=$(grep -o "SUGGEST_PROTO_TOKEN = '[^']*'" ../index.html | sed "s/.*'\(.*\)'/\1/")
[ -n "$WEB_TOKEN" ] || { echo "Could not read the web prototype's token from ../index.html." >&2; exit 1; }

echo "0/5 OpenAI key on Vercel"
if ! $VERCEL env ls production 2>/dev/null | grep -q "OPENAI_API_KEY"; then
  echo "    OPENAI_API_KEY is not set on Vercel yet. Add it first (paste the key when asked):" >&2
  echo "    npx -y vercel@51 env add OPENAI_API_KEY production" >&2
  exit 1
fi
echo "    found"
echo "1/5 Tests"
npm test --silent >/dev/null || { echo "Tests failed; nothing was changed." >&2; npm test; exit 1; }

echo "2/5 Environment variables (production)"
printf '%s' "$GT_KEY" | $VERCEL env add UNSTUCK_GT_KEY production --force --yes >/dev/null
if [ "$KEEP_WEB" = 1 ]; then
  printf '%s' "$WEB_TOKEN" | $VERCEL env add UNSTUCK_WEB_TOKEN production --force --yes >/dev/null
  echo "    web prototype token: kept"
else
  $VERCEL env rm UNSTUCK_WEB_TOKEN production --yes >/dev/null 2>&1 || true
  echo "    web prototype token: removed (its AI button will say Unauthorized)"
fi
$VERCEL env rm ANTHROPIC_API_KEY production --yes >/dev/null 2>&1 || true
$VERCEL env rm GEMINI_API_KEY production --yes >/dev/null 2>&1 || true
echo "    old ANTHROPIC_API_KEY and GEMINI_API_KEY removed (the proxy uses OPENAI_API_KEY)"

echo "3/5 Deploy"
$VERCEL --prod --yes >/dev/null

echo "4/5 Live checks (none of these reach OpenAI)"
status() { curl -s -o /dev/null -w '%{http_code}' -m 30 "$@"; }
FAIL=0
check() { # label, expected, actual
  if [ "$2" = "$3" ]; then echo "    ok   $1 ($3)"; else echo "    FAIL $1: expected $2, got $3"; FAIL=1; fi
}
check "no key is refused" 401 "$(status -X POST "$BASE/api/suggest" -H 'Content-Type: application/json' -d '{"task":"x"}')"
check "GuidedTrack key gets past the door" 400 "$(status -X POST "$BASE/api/suggest" -H 'Content-Type: application/json' -H "X-Unstuck-Key: $GT_KEY" -d '{"task":""}')"
if [ "$KEEP_WEB" = 1 ]; then WEB_EXPECTED=400; else WEB_EXPECTED=401; fi
check "public web token" "$WEB_EXPECTED" "$(status -X POST "$BASE/api/suggest" -H 'Content-Type: application/json' -H "X-Proto-Token: $WEB_TOKEN" -d '{"task":""}')"
check "old Anthropic endpoint is gone" 404 "$(status -X POST "$BASE/api/technique" -H 'Content-Type: application/json' -d '{}')"
[ "$FAIL" = 0 ] || { echo "Some checks failed: see above." >&2; exit 1; }

cat <<'TXT'
5/5 Done. Last steps only you can do, at https://platform.openai.com (about 5 minutes):
    - Settings > Limits (of the project that owns the key): set a monthly budget, e.g. $10.
      Check the page says requests stop when it is reached; if it only offers an alert, a
      prepaid credit balance with auto-recharge OFF is the hard stop.
    - Settings > Billing: keep auto-recharge off while testing.
    - The key should belong to its own project ("Unstuck") so its budget covers nothing else.
    Kill switch at any time: npx -y vercel@51 env add AI_ENABLED production --value 0 --force --yes
    then redeploy with npx -y vercel@51 --prod (or set aiEnabled = 0 in the GuidedTrack program).
TXT
