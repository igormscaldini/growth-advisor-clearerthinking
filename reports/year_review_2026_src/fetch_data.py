"""Raw pulls for the 2026 year review, all read-only, all into data/ (gitignored).

    .venv/bin/python reports/year_review_2026_src/fetch_data.py [stripe posts blog youtube misc]

With no argument it runs every pull. The subscriber walk is its own script (fetch_subscriptions.py,
about 40 minutes). Blog slugs and video ids come from data/sponsor_terms.json, the private file with
each sponsor's weeks, rate and cap (typed in from the Gmail threads; never committed).
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
import warnings
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

warnings.filterwarnings("ignore")
HERE = Path(__file__).parent
ROOT = HERE.parent.parent
DATA = HERE / "data"
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")
import local_ipv4  # noqa: E402

local_ipv4.force_ipv4()
import data_layer as dl  # noqa: E402

START, END = date(2026, 1, 1), date(2026, 12, 31)
POSTS_SINCE = datetime(2026, 10, 15, tzinfo=timezone.utc).timestamp()
YOUTUBE_FEED = "https://www.youtube.com/feeds/videos.xml?channel_id=UC1FD7JbC1p6PvlL0NBIiDtQ"


def save(name: str, obj) -> None:
    DATA.mkdir(exist_ok=True)
    (DATA / name).write_text(json.dumps(obj, indent=1, default=str))
    print("saved", name)


def stripe() -> None:
    """Stripe aggregates for the year. No customer, no email, no charge id."""
    monthly = defaultdict(lambda: defaultdict(float))
    for row in dl.stripe_revenue_by_category_daily(START, END):
        for key, value in row.items():
            if key != "date":
                monthly[row["date"][:7]][key] += value
    other = defaultdict(lambda: [0.0, 0])
    for row in dl.stripe_other_revenue_daily(START, END):
        other[row["label"]][0] += row["amount"]
        other[row["label"]][1] += row["count"]
    metrics = dl.stripe_metrics(START, END)
    save("stripe.json", {
        "by_category": dl.stripe_revenue_by_category(START, END),
        "monthly_by_category": {m: {k: round(v, 2) for k, v in d.items()} for m, d in sorted(monthly.items())},
        "by_product": dl.stripe_revenue_by_product(START, END),
        "other_by_label": {k: {"amount": round(v[0], 2), "count": v[1]} for k, v in other.items()},
        "stripe_metrics": {k: v for k, v in metrics.items() if not isinstance(v, (list, dict))},
        "current_mrr": dl.stripe_current_mrr(),
        "active_subs": dl.stripe_active_subscriber_count(),
        "mrr_history": dl.stripe_mrr_history(START, END),
        "new_subs_monthly": dl.stripe_new_subscribers_monthly(),
    })


def posts() -> None:
    """Every beehiiv post since mid October with its email stats (the sponsored editions are among them)."""
    pub = os.environ["BEEHIIV_PUB_CLEARER_THINKING"].strip()
    headers = {"Authorization": "Bearer " + os.environ["BEEHIIV_API_KEY"].strip()}
    found, page = [], 1
    while True:
        body = dl._beehiiv_get(f"{dl.BEEHIIV_BASE}/publications/{pub}/posts", headers=headers,
                               params={"limit": 100, "page": page, "expand[]": "stats"}).json()
        batch = body.get("data") or []
        found.extend(batch)
        if not batch or page >= (body.get("total_pages") or 1):
            break
        page += 1
    keep = []
    for p in found:
        ts = p.get("publish_date") or p.get("displayed_date") or 0
        if ts < POSTS_SINCE:
            continue
        email = (p.get("stats") or {}).get("email") or {}
        keep.append({"id": p["id"], "status": p.get("status"), "ts": ts, "subject": p.get("subject_line") or p.get("title"),
                     "recipients": email.get("recipients"), "opens": email.get("opens"),
                     "unique_opens": email.get("unique_opens"), "read_at": datetime.now(timezone.utc).isoformat()})
    save("posts.json", sorted(keep, key=lambda r: r["ts"]))


def blog() -> None:
    """GA4 page views of each sponsored article by session source and medium, from its publication day."""
    from google.analytics.data_v1beta.types import DateRange, Dimension, Filter, FilterExpression, Metric, RunReportRequest
    from ga4_client import get_client, property_path

    terms = json.loads((DATA / "sponsor_terms.json").read_text())
    out = {}
    for deal in terms["deals"]:
        for week in deal["weeks"]:
            slug = week.get("blog_slug")
            if not slug:
                continue
            response = get_client().run_report(RunReportRequest(
                property=property_path(),
                date_ranges=[DateRange(start_date=week["blog_from"], end_date=END.isoformat())],
                dimensions=[Dimension(name="sessionSource"), Dimension(name="sessionMedium")],
                metrics=[Metric(name="screenPageViews")],
                dimension_filter=FilterExpression(filter=Filter(field_name="pagePath", string_filter=Filter.StringFilter(
                    value=f"/post/{slug}", match_type=Filter.StringFilter.MatchType.BEGINS_WITH))),
                limit=10000))
            out[slug] = [{"source": r.dimension_values[0].value, "medium": r.dimension_values[1].value,
                          "views": int(r.metric_values[0].value)} for r in response.rows]
    save("blog_views.json", out)


def youtube() -> None:
    """Public view counts of the channel's 15 newest videos (the public feed; no key, no login)."""
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015", "m": "http://search.yahoo.com/mrss/"}
    with urllib.request.urlopen(urllib.request.Request(YOUTUBE_FEED, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as response:
        root = ET.fromstring(response.read())
    videos = {}
    for entry in root.findall("a:entry", ns):
        group = entry.find("m:group", ns)
        videos[entry.find("yt:videoId", ns).text] = {
            "title": entry.find("a:title", ns).text, "published": entry.find("a:published", ns).text[:10],
            "views": int(group.find("m:community", ns).find("m:statistics", ns).attrib["views"])}
    save("youtube.json", videos)


def misc() -> None:
    """Search position for "personality test" by month, the year's ad spend, December on beehiiv."""
    from gsc_client import SITE_URL, get_client

    gsc = get_client()

    def position(start, end, country=None):
        filters = [{"dimension": "query", "operator": "equals", "expression": "personality test"}]
        if country:
            filters.append({"dimension": "country", "operator": "equals", "expression": country})
        rows = gsc.searchanalytics().query(siteUrl=SITE_URL, body={
            "startDate": start, "endDate": end, "dimensions": [], "dimensionFilterGroups": [{"filters": filters}]}).execute().get("rows", [])
        return {k: rows[0][k] for k in ("position", "clicks", "impressions")} if rows else None

    last_day = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 28]   # December read to the 28th: GSC lags about 3 days
    monthly = {}
    for month in range(1, 13):
        start, end = f"2026-{month:02d}-01", f"2026-{month:02d}-{last_day[month - 1]:02d}"
        monthly[start[:7]] = {"all": position(start, end), "us": position(start, end, "usa")}
    ads = dl.google_ads_metrics(START, END)
    december = dl.beehiiv_metrics(date(2026, 12, 1), END)
    save("misc.json", {"gsc_monthly": monthly,
                       "ads": {k: v for k, v in ads.items() if not isinstance(v, (list, dict))},
                       "beehiiv_dec": {k: v for k, v in december.items() if not isinstance(v, (list, dict))}})


PULLS = {"stripe": stripe, "posts": posts, "blog": blog, "youtube": youtube, "misc": misc}

if __name__ == "__main__":
    for name in (sys.argv[1:] or list(PULLS)):
        PULLS[name]()
