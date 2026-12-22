"""Shared GA4 client — loads OAuth creds from secrets/ga4-token.json."""
import os
from pathlib import Path

from dotenv import load_dotenv
from google.analytics.data_v1beta import BetaAnalyticsDataClient
from google.oauth2.credentials import Credentials

load_dotenv()

ROOT = Path(__file__).parent
TOKEN_FILE = (ROOT / os.getenv("GA4_TOKEN_FILE", "./secrets/ga4-token.json")).resolve()
PROPERTY_ID = os.getenv("GA4_PROPERTY_ID")


# "Users" in this project means website visitors: GA4's `activeUsers`, the figure GA4's own
# reports show as Users. Never `totalUsers` for a count that is not limited to real pages: it
# counts every client id that sent any event, and Igor's email-open pixel sends one `email_open`
# per opened newsletter with no session. Measured 2026-12-22: Nov 23 to Dec 22 totalUsers
# 256,670 against activeUsers 79,490 (and 32,086 against 3,415 on a send day); the pixel has
# fired since March 2026 (504,070 such "users" in April alone). In June 2026, a month almost
# free of it, the two metrics were 1.3% apart (49,900 and 49,253).
USERS_METRIC = "activeUsers"

# Events sent to this property by a server, not by a visit to the site. Today they count as no
# active user and no session, but that is the tracker's choice, not GA4's: in June 2026 a test
# of the email tracker sent 8 opens that GA4 counted as 8 active users and 8 sessions. So every
# whole-property count of visitors, sessions or pageviews also carries website_only().
NON_VISIT_EVENTS = ("email_open",)


def website_only():
    """Dimension filter that leaves out NON_VISIT_EVENTS: a user or session is counted only for
    its other events. A no-op on today's data (79,491 against 79,490 users, Nov 23 to Dec 22, 2026)."""
    from google.analytics.data_v1beta.types import Filter, FilterExpression

    return FilterExpression(not_expression=FilterExpression(filter=Filter(
        field_name="eventName", in_list_filter=Filter.InListFilter(values=list(NON_VISIT_EVENTS)))))


def get_client() -> BetaAnalyticsDataClient:
    if not TOKEN_FILE.exists():
        raise SystemExit(f"Missing {TOKEN_FILE}. Run `python auth_ga4.py` first.")
    creds = Credentials.from_authorized_user_file(str(TOKEN_FILE))
    return BetaAnalyticsDataClient(credentials=creds)


def property_path() -> str:
    if not PROPERTY_ID:
        raise SystemExit("GA4_PROPERTY_ID not set in .env")
    return f"properties/{PROPERTY_ID}"
