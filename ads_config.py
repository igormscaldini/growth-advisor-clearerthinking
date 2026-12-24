"""Igor's settings for the Google Ads agent: which campaigns it manages and how much it may spend.

The hard limits on each kind of change are in ads_actions.LIMITS. This file is the part that is
meant to be edited: add a campaign here and the agent starts managing it; remove it and the agent
never touches it again. A campaign that is not listed is never changed, only reported when enabled.
"""
from __future__ import annotations

# campaign id -> what the agent needs to know about it.
#   tag            the utm_campaign value in the campaign's final URL. beehiiv stores it on each
#                  subscriber, and it is the ONLY way to tell which campaign a subscriber came from
#                  (beehiiv stores no country), so every campaign needs its own.
#   regime_start   first day of the campaign's current set-up. Subscribers from before it are left
#                  out of the quality reading (e.g. the day its countries changed).
#   countries      geo target ids of the countries where this campaign's subscribers are known to
#                  open: what the agent applies to a campaign it meets for the first time, and what
#                  it cuts the campaign back to when its subscribers fail the quality floor while it
#                  reaches further (no country target, or countries outside this list).
#   candidate_countries  the countries the agent may put on test, two at a time and in this order,
#                  once the campaign passes the floor and every subscriber's tag names the country of
#                  the click. A tested country is kept only if its own subscribers open. The agent
#                  never adds a country that is in neither list.
#   theme          one line for the model that judges search terms and placements.
# US, UK, Canada, Australia, Germany, France, Netherlands, Switzerland: the Rationality Test campaign's
# targets until 2026-11-29 and again from 2026-12-24. Sign-ups of Oct 28 to Nov 28 there cost $2.95
# each and opened at 94% of the organic rate (measured 2026-12-22).
CORE_COUNTRIES = [2840, 2826, 2124, 2036, 2276, 2250, 2528, 2756]
# Ireland, New Zealand, Sweden, Denmark, Norway, Finland, Singapore, Belgium, Austria: rich countries
# where English is native or widely read (the newsletter is in English). Ids checked against Google's
# list on 2026-12-24.
CANDIDATE_COUNTRIES = [2372, 2554, 2752, 2208, 2578, 2246, 2702, 2056, 2040]

CAMPAIGNS = {
    23221804730: {
        "name": "[PMAX] Rationality Test",
        "tag": "rationality_test_pmax",
        # Worldwide from 2026-11-29 (the 8 targets were removed in the Google Ads UI) to 2026-12-24,
        # when Igor said "restore the countries": the reading starts again the day after.
        "regime_start": "2026-12-25",
        "countries": CORE_COUNTRIES,
        "candidate_countries": CANDIDATE_COUNTRIES,
        "theme": ("A free 8-minute online test of how rational a person's thinking is (reasoning styles, "
                  "cognitive biases, decision making), for curious adults. The person gets a report and "
                  "is asked for an email address to join the Clearer Thinking newsletter."),
    },
}

# Igor's hard rule (2026-12-24): never more than this a day. It is the sum of the daily budgets of
# every ENABLED campaign in the account, listed above or not: the agent never raises a budget past
# it, and cuts the campaigns it manages at once when someone else pushes the account over it.
# Raising spend is Igor's decision: change the number here.
TOTAL_DAILY_BUDGET_CAP = 50.0

# Switch a whole kind of change off without touching code.
LEVERS = {
    "emergency_pause": True,       # pause a campaign that spends and has stopped producing sign-ups
    "negative_keywords": True,     # block search terms (brand searches, irrelevant searches)
    "placement_exclusions": True,  # block unsuitable videos, sites and apps (account level)
    "budgets": True,               # budget follows who opens: toward the cheapest readers, down when a
                                   # campaign fails the floor, back up when it passes (never past the cap)
    "pause_assets": True,          # switch off the weakest headline, description or image
    "new_text_assets": True,       # add headlines and descriptions in the Clearer Thinking voice
    "locations": True,             # countries: apply the list, cut back to it, drop a country that fails
    "country_tests": True,         # ...and put candidate countries on test (off = never add a new one)
    "tracking_tag": True,          # write the place, device and asset group of each click into the tag
}

# Search terms that mean the person already knows Clearer Thinking (Igor's rule since 2026-11-27:
# ads should reach only people who never heard of CT).
BRAND_PATTERN = (r"clearer\s*think|clear\s*thinking\s*org|clearthinking|clear\s*thinker|"
                 r"spencer\s*greenberg|how\s+rational\s+are\s+you")
