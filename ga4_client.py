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


def get_client() -> BetaAnalyticsDataClient:
    if not TOKEN_FILE.exists():
        raise SystemExit(f"Missing {TOKEN_FILE}. Run `python auth_ga4.py` first.")
    creds = Credentials.from_authorized_user_file(str(TOKEN_FILE))
    return BetaAnalyticsDataClient(credentials=creds)


def property_path() -> str:
    if not PROPERTY_ID:
        raise SystemExit("GA4_PROPERTY_ID not set in .env")
    return f"properties/{PROPERTY_ID}"
