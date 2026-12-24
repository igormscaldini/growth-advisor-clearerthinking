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
#   countries      geo target ids Igor has DECIDED the campaign runs in, or None while he has not
#                  decided. With a list, the agent makes the live targets match it, once; a later
#                  difference is a change someone made by hand and is reported, never reverted.
#   proven_countries  where this campaign's subscribers are known to open (shown in the report
#                  when the campaign fails the quality floor with no country targets). Never applied.
#   theme          one line for the model that judges search terms and placements.
# US, UK, Canada, Australia, Germany, France, Netherlands, Switzerland: the Rationality Test campaign's
# targets until 2026-11-29 and again from 2026-12-24. Sign-ups of Oct 28 to Nov 28 there cost $2.95
# each and opened at 94% of the organic rate (measured 2026-12-22).
CORE_COUNTRIES = [2840, 2826, 2124, 2036, 2276, 2250, 2528, 2756]

CAMPAIGNS = {
    23221804730: {
        "name": "[PMAX] Rationality Test",
        "tag": "rationality_test_pmax",
        # Worldwide from 2026-11-29 (the 8 targets were removed in the Google Ads UI) to 2026-12-24,
        # when Igor said "restore the countries": the reading starts again the day after.
        "regime_start": "2026-12-25",
        "countries": CORE_COUNTRIES,
        "proven_countries": CORE_COUNTRIES,
        "theme": ("A free 8-minute online test of how rational a person's thinking is (reasoning styles, "
                  "cognitive biases, decision making), for curious adults. The person gets a report and "
                  "is asked for an email address to join the Clearer Thinking newsletter."),
    },
}

# The agent may move budget between managed campaigns but the sum of their daily budgets can never
# go above this. Raising spend is Igor's decision: change the number here.
TOTAL_DAILY_BUDGET_CAP = 50.0

# Switch a whole kind of change off without touching code.
LEVERS = {
    "emergency_pause": True,       # pause a campaign that spends and has stopped producing sign-ups
    "negative_keywords": True,     # block search terms (brand searches, irrelevant searches)
    "placement_exclusions": True,  # block unsuitable videos, sites and apps (account level)
    "budgets": True,               # move budget toward the campaign with the cheapest readers
    "pause_assets": True,          # switch off the weakest headline, description or image
    "new_text_assets": True,       # add headlines and descriptions in the Clearer Thinking voice
    "locations": True,             # make a campaign's countries match its `countries` list above
}

# Search terms that mean the person already knows Clearer Thinking (Igor's rule since 2026-11-27:
# ads should reach only people who never heard of CT).
BRAND_PATTERN = (r"clearer\s*think|clear\s*thinking\s*org|clearthinking|clear\s*thinker|"
                 r"spencer\s*greenberg|how\s+rational\s+are\s+you")
