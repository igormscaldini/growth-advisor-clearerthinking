"""Data fetching layer for the dashboard. All functions are date-range scoped and cached for 10 minutes."""
import os
import json
from pathlib import Path
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Optional

import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

CACHE_TTL = 600  # 10 minutes

# Stripe charges whose money is already booked in a manual line of fetch_snapshot.MANUAL_REVENUE
# (a sponsor or an affiliate partner who paid through Stripe), so every Stripe revenue metric
# skips them to avoid counting the money twice. Add the charge id (Stripe dashboard > Payments)
# whenever such a payment arrives: until then it sits in the "Other" line, where the dashboard's
# breakdown names it OTHER_REVENUE_PARTNER.
MANUAL_REVENUE_CHARGE_IDS: dict[str, str] = {
    "ch_3UDUoQAoBs2tgN9p0mf60Ez6": "Game Over (Jesse), $1,500 on 2026-09-08",
    "ch_3USNTQAoBs2tgN9p0boNJlxb": "Settled (Ann Don Bosco), $1,500 on 2026-10-19 (newsletter sponsorship, manual line already counts it)",
    "ch_3UcmEpAoBs2tgN9p0ZcDupga": "Non-Trivial, $1,500 on 2026-11-17 (newsletter sponsorship of Nov 5, in Content Sponsorships)",
    "py_3UkETmAoBs2tgN9p1OO3WOz9": "Reconstellation, $500 on 2026-12-08 (affiliate commission, in Affiliates)",
}

# The tip jar (wix/tip_jar_web.html, newsletter_snippets/tip_jar_newsletter.html) is one Stripe
# Payment Link, buy.stripe.com/cNibJ00w343p1jTgX1ak00E. A tip is recognised by its payment intent
# (stripe_tip_jar_intents), never by its amount: a $9 tip would otherwise count as a PDF sale.
TIP_JAR_PAYMENT_LINK = "plink_1UnRz3AoBs2tgN9pF6QjibLt"

REVENUE_CATEGORIES = ("subscriptions", "pdf", "cognitive", "tips", "other")

# What the "other" category is made of (the dashboard's tooltip on that line). A charge is named
# by the product of its Checkout Session: the first rule whose lowercase text the product name
# contains. Product names can hold personal data (one is a customer's email address), so only
# these fixed labels leave this module, never the name itself.
OTHER_REVENUE_PARTNER = "Sponsor or affiliate payment (check that no manual line counts it too)"
OTHER_REVENUE_UNNAMED = "Custom payment links and payments with no product name"
OTHER_REVENUE_LABELS: tuple[tuple[str, str], ...] = (
    ("one-time contribution", "Donations (one-time contribution link)"),
    ("clearer thinking supporter", "Clearer Thinking Supporter, one-time payments"),
    ("life-changing questions", "Life-Changing Questions Deck"),
    ("principles poster", "Personalised principles poster"),
    ("sponsor", OTHER_REVENUE_PARTNER),
    ("affiliate", OTHER_REVENUE_PARTNER),
)


def _charge_bucket(ch, tip_intents: frozenset = frozenset()) -> Optional[tuple[str, int]]:
    """(revenue category, net cents) for one Stripe charge, or None when it must not count.

    Skipped: charges that did not succeed, fully refunded ones, and payments a manual revenue
    line already counts (MANUAL_REVENUE_CHARGE_IDS). Categories, first match wins:
    - tips: the charge's payment intent is one of `tip_intents` (stripe_tip_jar_intents), any amount
    - subscriptions: the charge came from an invoice OR its description starts with "Subscription"
    - pdf: $9.00 charges (Personality Test PDF)
    - cognitive: $35.00 or $17.50 charges (Cognitive Assessment)
    - other: everything else
    Net of refunds (amount - amount_refunded).
    """
    if getattr(ch, "status", None) != "succeeded" or getattr(ch, "id", None) in MANUAL_REVENUE_CHARGE_IDS:
        return None
    amount = ch.amount or 0
    net = amount - (getattr(ch, "amount_refunded", 0) or 0)
    if net <= 0:
        return None
    if getattr(ch, "payment_intent", None) in tip_intents:
        return "tips", net
    desc = (getattr(ch, "description", "") or "").lower().strip()
    if getattr(ch, "invoice", None) or desc.startswith("subscription"):
        return "subscriptions", net
    if amount == 900:
        return "pdf", net
    if amount in (3500, 1750):
        return "cognitive", net
    return "other", net


# =============================================================================
# GA4
# =============================================================================
@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def ga4_audience_metrics(start: date, end: date) -> dict:
    """Top-line GA4 metrics + custom event counts. `users` = website visitors (ga4_client.USERS_METRIC)."""
    from google.analytics.data_v1beta.types import (
        DateRange,
        Dimension,
        Filter,
        FilterExpression,
        Metric,
        RunReportRequest,
    )
    from ga4_client import USERS_METRIC, get_client, property_path, website_only

    client = get_client()
    rng = DateRange(start_date=str(start), end_date=str(end))

    # Top-line: users + sessions
    top = client.run_report(RunReportRequest(
        property=property_path(),
        date_ranges=[rng],
        metrics=[Metric(name=USERS_METRIC), Metric(name="sessions"), Metric(name="screenPageViews")],
        dimension_filter=website_only(),
    ))
    if top.rows:
        users = int(top.rows[0].metric_values[0].value)
        sessions = int(top.rows[0].metric_values[1].value)
        pageviews = int(top.rows[0].metric_values[2].value)
    else:
        users = sessions = pageviews = 0

    # Custom events: "Viewed Privacy Policy" + "Submitted Email"
    def event_count(name: str) -> int:
        resp = client.run_report(RunReportRequest(
            property=property_path(),
            date_ranges=[rng],
            dimensions=[Dimension(name="eventName")],
            metrics=[Metric(name="eventCount")],
            dimension_filter=FilterExpression(
                filter=Filter(field_name="eventName", string_filter=Filter.StringFilter(value=name)),
            ),
        ))
        return int(resp.rows[0].metric_values[0].value) if resp.rows else 0

    return {
        "users": users,
        "sessions": sessions,
        "pageviews": pageviews,
        "modules_started": event_count("Viewed Privacy Policy"),
        "modules_finished": event_count("Submitted Email"),
    }


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def ga4_daily_users(start: date, end: date) -> list[dict]:
    """Daily users for the time series chart."""
    from google.analytics.data_v1beta.types import DateRange, Dimension, Metric, OrderBy, RunReportRequest
    from ga4_client import USERS_METRIC, get_client, property_path, website_only

    resp = get_client().run_report(RunReportRequest(
        property=property_path(),
        date_ranges=[DateRange(start_date=str(start), end_date=str(end))],
        dimensions=[Dimension(name="date")],
        metrics=[Metric(name=USERS_METRIC)],
        dimension_filter=website_only(),
        order_bys=[OrderBy(dimension=OrderBy.DimensionOrderBy(dimension_name="date"))],
    ))
    out = []
    for row in resp.rows:
        d = row.dimension_values[0].value  # YYYYMMDD
        out.append({
            "date": f"{d[:4]}-{d[4:6]}-{d[6:8]}",
            "users": int(row.metric_values[0].value),
        })
    return out


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def ga4_daily_users_and_events(start: date, end: date) -> list[dict]:
    """Daily users + Modules Started (Viewed Privacy Policy) + Modules Finished (Submitted Email)."""
    from google.analytics.data_v1beta.types import (
        DateRange,
        Dimension,
        Filter,
        FilterExpression,
        FilterExpressionList,
        Metric,
        OrderBy,
        RunReportRequest,
    )
    from ga4_client import USERS_METRIC, get_client, property_path, website_only

    client = get_client()
    rng = DateRange(start_date=str(start), end_date=str(end))

    users = client.run_report(RunReportRequest(
        property=property_path(),
        date_ranges=[rng],
        dimensions=[Dimension(name="date")],
        metrics=[Metric(name=USERS_METRIC)],
        dimension_filter=website_only(),
        order_bys=[OrderBy(dimension=OrderBy.DimensionOrderBy(dimension_name="date"))],
    ))
    users_by_date = {r.dimension_values[0].value: int(r.metric_values[0].value) for r in users.rows}

    evts = client.run_report(RunReportRequest(
        property=property_path(),
        date_ranges=[rng],
        dimensions=[Dimension(name="date"), Dimension(name="eventName")],
        metrics=[Metric(name="eventCount")],
        dimension_filter=FilterExpression(or_group=FilterExpressionList(expressions=[
            FilterExpression(filter=Filter(field_name="eventName", string_filter=Filter.StringFilter(value="first_visit"))),
            FilterExpression(filter=Filter(field_name="eventName", string_filter=Filter.StringFilter(value="Viewed Privacy Policy"))),
            FilterExpression(filter=Filter(field_name="eventName", string_filter=Filter.StringFilter(value="Accepted Privacy Policy"))),
            FilterExpression(filter=Filter(field_name="eventName", string_filter=Filter.StringFilter(value="Submitted Email"))),
        ])),
    ))
    events_by_date: dict[str, dict[str, int]] = {}
    for r in evts.rows:
        d = r.dimension_values[0].value
        e = r.dimension_values[1].value
        events_by_date.setdefault(d, {})[e] = int(r.metric_values[0].value)

    out = []
    all_dates = sorted(set(users_by_date) | set(events_by_date))
    for d in all_dates:
        out.append({
            "date": f"{d[:4]}-{d[4:6]}-{d[6:8]}",
            "users": users_by_date.get(d, 0),
            "first_visit": events_by_date.get(d, {}).get("first_visit", 0),
            "modules_started": events_by_date.get(d, {}).get("Viewed Privacy Policy", 0),
            "accepted_privacy": events_by_date.get(d, {}).get("Accepted Privacy Policy", 0),
            "modules_finished": events_by_date.get(d, {}).get("Submitted Email", 0),
        })
    return out


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def ga4_funnel_events(start: date, end: date) -> dict:
    """Counts for the 3-step funnel."""
    from google.analytics.data_v1beta.types import (
        DateRange,
        Dimension,
        Filter,
        FilterExpression,
        Metric,
        RunReportRequest,
    )
    from ga4_client import get_client, property_path

    client = get_client()
    rng = DateRange(start_date=str(start), end_date=str(end))

    def count(event: str) -> int:
        resp = client.run_report(RunReportRequest(
            property=property_path(),
            date_ranges=[rng],
            dimensions=[Dimension(name="eventName")],
            metrics=[Metric(name="eventCount")],
            dimension_filter=FilterExpression(
                filter=Filter(field_name="eventName", string_filter=Filter.StringFilter(value=event)),
            ),
        ))
        return int(resp.rows[0].metric_values[0].value) if resp.rows else 0

    return {
        "viewed_privacy": count("Viewed Privacy Policy"),
        "accepted_privacy": count("Accepted Privacy Policy"),
        "submitted_email": count("Submitted Email"),
    }


def ga4_funnel_by_page_daily(start: date, end: date) -> list[dict]:
    """Daily funnel-event counts per tool page, restricted to programs.clearerthinking.org.

    Returns rows: {date, page, first_visit, viewed_privacy, accepted_privacy, submitted_email}
    where `page` is the GA4 pagePath (e.g. "/personality-test.html"). The frontend slices
    these to the active date range to build a per-tool funnel.
    """
    from google.analytics.data_v1beta.types import (
        DateRange,
        Dimension,
        Filter,
        FilterExpression,
        FilterExpressionList,
        Metric,
        RunReportRequest,
    )
    from ga4_client import get_client, property_path

    client = get_client()
    rng = DateRange(start_date=str(start), end_date=str(end))
    step_key = {
        "first_visit": "first_visit",
        "Viewed Privacy Policy": "viewed_privacy",
        "Accepted Privacy Policy": "accepted_privacy",
        "Submitted Email": "submitted_email",
    }

    resp = client.run_report(RunReportRequest(
        property=property_path(),
        date_ranges=[rng],
        dimensions=[Dimension(name="date"), Dimension(name="pagePath"), Dimension(name="eventName")],
        metrics=[Metric(name="eventCount")],
        dimension_filter=FilterExpression(and_group=FilterExpressionList(expressions=[
            FilterExpression(filter=Filter(
                field_name="hostName",
                string_filter=Filter.StringFilter(value="programs.clearerthinking.org"),
            )),
            FilterExpression(or_group=FilterExpressionList(expressions=[
                FilterExpression(filter=Filter(field_name="eventName", string_filter=Filter.StringFilter(value=ev)))
                for ev in step_key
            ])),
        ])),
        limit=250000,
    ))

    by: dict[tuple[str, str], dict[str, int]] = {}
    for r in resp.rows:
        d = r.dimension_values[0].value
        page = r.dimension_values[1].value
        ev = r.dimension_values[2].value
        cnt = int(r.metric_values[0].value)
        key = (f"{d[:4]}-{d[4:6]}-{d[6:8]}", page)
        bucket = by.setdefault(key, {"first_visit": 0, "viewed_privacy": 0, "accepted_privacy": 0, "submitted_email": 0})
        bucket[step_key[ev]] += cnt

    return [
        {"date": d, "page": page, **counts}
        for (d, page), counts in by.items()
    ]


# =============================================================================
# Stripe
# =============================================================================
def _to_monthly(unit_amount: int, interval: str, interval_count: int, quantity: int) -> float:
    """Normalize a Stripe price interval to a monthly USD figure."""
    months_in_period = {"day": 1 / 30.4, "week": 1 / 4.33, "month": 1, "year": 12}.get(interval, 1)
    period_months = months_in_period * (interval_count or 1)
    if period_months == 0:
        return 0.0
    return (unit_amount / 100.0) * quantity / period_months


def _date_to_ts(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def stripe_metrics(start: date, end: date) -> dict:
    """Total + daily revenue, split by subscription (paid invoices) vs one-time (charges - invoices)."""
    from stripe_client import get_client

    s = get_client()
    start_ts = _date_to_ts(start)
    end_ts = _date_to_ts(end) + 86400

    # Total revenue from all successful charges (both subscription + one-time), minus the
    # sponsor and affiliate payments that the manual revenue lines already count.
    gross = 0
    refunded = 0
    daily_total: dict[str, int] = defaultdict(int)
    for ch in s.Charge.list(created={"gte": start_ts, "lt": end_ts}, limit=100).auto_paging_iter():
        if ch.status != "succeeded" or ch.id in MANUAL_REVENUE_CHARGE_IDS:
            continue
        amt = ch.amount or 0
        refund = getattr(ch, "amount_refunded", 0) or 0
        gross += amt
        refunded += refund
        net = amt - refund
        d = datetime.fromtimestamp(ch.created, tz=timezone.utc).date().isoformat()
        daily_total[d] += net

    # Subscription revenue from paid invoices
    sub_total = 0
    daily_sub: dict[str, int] = defaultdict(int)
    for inv in s.Invoice.list(created={"gte": start_ts, "lt": end_ts}, limit=100, status="paid").auto_paging_iter():
        amt = getattr(inv, "amount_paid", 0) or 0
        sub_total += amt
        d = datetime.fromtimestamp(inv.created, tz=timezone.utc).date().isoformat()
        daily_sub[d] += amt

    daily_rows = []
    cur = start
    while cur <= end:
        di = cur.isoformat()
        total_d = daily_total.get(di, 0)
        sub_d = min(daily_sub.get(di, 0), total_d)  # cap so non_sub never goes negative
        non_sub_d = total_d - sub_d
        daily_rows.append({
            "date": di,
            "subscription": sub_d / 100,
            "non_subscription": non_sub_d / 100,
            "total": total_d / 100,
        })
        cur += timedelta(days=1)

    net_total = gross - refunded
    sub_net = min(sub_total, net_total)

    return {
        "revenue_usd": net_total / 100,
        "gross_usd": gross / 100,
        "refunded_usd": refunded / 100,
        "subscription_usd": sub_net / 100,
        "non_subscription_usd": (net_total - sub_net) / 100,
        "daily": [{"date": r["date"], "revenue": r["total"]} for r in daily_rows],
        "daily_split": daily_rows,
    }


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def stripe_mrr_history(start: date, end: date) -> list[dict]:
    """Daily MRR snapshot computed from current + canceled subscriptions."""
    from stripe_client import get_client

    s = get_client()
    subs: list[dict] = []
    for status in ("active", "canceled"):
        for sub in s.Subscription.list(status=status, limit=100).auto_paging_iter():
            for item in sub["items"]["data"]:
                price = item.price
                recurring = getattr(price, "recurring", None)
                interval = getattr(recurring, "interval", "month") if recurring else "month"
                interval_count = getattr(recurring, "interval_count", 1) if recurring else 1
                unit_amount = getattr(price, "unit_amount", 0) or 0
                quantity = getattr(item, "quantity", 1) or 1
                monthly = _to_monthly(unit_amount, interval, interval_count, quantity)
                created = datetime.fromtimestamp(sub.created, tz=timezone.utc).date()
                ended_ts = getattr(sub, "ended_at", None) or getattr(sub, "canceled_at", None)
                ended = datetime.fromtimestamp(ended_ts, tz=timezone.utc).date() if ended_ts else None
                subs.append({"created": created, "ended": ended, "mrr": monthly})

    rows = []
    cur = start
    while cur <= end:
        mrr = sum(x["mrr"] for x in subs if x["created"] <= cur and (x["ended"] is None or x["ended"] >= cur))
        rows.append({"date": cur.isoformat(), "mrr": round(mrr, 2)})
        cur += timedelta(days=1)
    return rows


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def stripe_current_mrr() -> float:
    """Current MRR snapshot summed across all active subscriptions, normalized to monthly."""
    from stripe_client import get_client

    s = get_client()
    mrr = 0.0
    for sub in s.Subscription.list(status="active", limit=100).auto_paging_iter():
        for item in sub["items"]["data"]:
            price = item.price
            recurring = getattr(price, "recurring", None)
            interval = getattr(recurring, "interval", "month") if recurring else "month"
            interval_count = getattr(recurring, "interval_count", 1) if recurring else 1
            unit_amount = getattr(price, "unit_amount", 0) or 0
            quantity = getattr(item, "quantity", 1) or 1
            mrr += _to_monthly(unit_amount, interval, interval_count, quantity)
    return round(mrr, 2)


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def stripe_active_subscriber_count() -> int:
    """Count of Stripe subscriptions with status='active' (live snapshot)."""
    from stripe_client import get_client

    s = get_client()
    return sum(1 for _ in s.Subscription.list(status="active", limit=100).auto_paging_iter())


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def stripe_new_subscribers_monthly() -> list[dict]:
    """All-time monthly counts of new + cancelled subscriptions from Stripe.

    Pulls every subscription regardless of status. New subs are bucketed by `created`
    month; cancellations by `canceled_at` month (when user requested cancel).
    Returns a chronologically sorted list of {month, new, cancelled} dicts with
    zero-fills for any gap months between the earliest event and today.
    """
    from stripe_client import get_client

    s = get_client()
    new_counts: dict[str, int] = defaultdict(int)
    cancelled_counts: dict[str, int] = defaultdict(int)
    for sub in s.Subscription.list(status="all", limit=100).auto_paging_iter():
        created = getattr(sub, "created", None)
        if created:
            dt = datetime.fromtimestamp(created, tz=timezone.utc)
            new_counts[f"{dt.year:04d}-{dt.month:02d}"] += 1
        cancel_ts = getattr(sub, "canceled_at", None)
        if cancel_ts:
            dt = datetime.fromtimestamp(cancel_ts, tz=timezone.utc)
            cancelled_counts[f"{dt.year:04d}-{dt.month:02d}"] += 1

    all_months = set(new_counts) | set(cancelled_counts)
    if not all_months:
        return []

    first_y, first_m = map(int, sorted(all_months)[0].split("-"))
    now = datetime.now(tz=timezone.utc)
    out = []
    y, m = first_y, first_m
    while (y, m) <= (now.year, now.month):
        key = f"{y:04d}-{m:02d}"
        out.append({
            "month": key,
            "new": new_counts.get(key, 0),
            "cancelled": cancelled_counts.get(key, 0),
        })
        m += 1
        if m > 12:
            m, y = 1, y + 1
    return out


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def stripe_new_subscribers_daily(start: date, end: date) -> dict:
    """New Stripe subscriptions created within [start, end], bucketed by day.

    Counts new subscriptions only (by `created`); no churn/cancellation. Returns
    {"total", "daily": [{date, count}], "error"} — shaped like the other daily cards.
    """
    from stripe_client import get_client

    s = get_client()
    start_ts = int(datetime(start.year, start.month, start.day, tzinfo=timezone.utc).timestamp())
    end_ts = int(datetime(end.year, end.month, end.day, 23, 59, 59, tzinfo=timezone.utc).timestamp())
    daily: dict[str, int] = defaultdict(int)
    total = 0
    for sub in s.Subscription.list(
        status="all", limit=100, created={"gte": start_ts, "lte": end_ts}
    ).auto_paging_iter():
        created = getattr(sub, "created", None)
        if created is None:
            continue
        d = datetime.fromtimestamp(created, tz=timezone.utc).date()
        if start <= d <= end:
            daily[d.isoformat()] += 1
            total += 1
    rows = [{"date": k, "count": v} for k, v in sorted(daily.items())]
    return {"total": total, "daily": rows, "error": None}


@st.cache_data(ttl=3600, show_spinner=False)  # GSC has 3-day lag — refreshing more often is wasted
def gsc_keyword_position(keyword: str) -> dict:
    """Average GSC position for a specific keyword, last 28 days (with GSC's 3-day lag)."""
    from gsc_client import SITE_URL, get_client

    end = date.today() - timedelta(days=3)
    start = end - timedelta(days=27)
    resp = get_client().searchanalytics().query(
        siteUrl=SITE_URL,
        body={
            "startDate": str(start),
            "endDate": str(end),
            "dimensions": ["query"],
            "rowLimit": 1,
            "dimensionFilterGroups": [{
                "filters": [{
                    "dimension": "query",
                    "operator": "equals",
                    "expression": keyword,
                }],
            }],
        },
    ).execute()
    rows = resp.get("rows", [])
    if not rows:
        return {"position": None, "clicks": 0, "impressions": 0, "keyword": keyword}
    return {
        "position": rows[0]["position"],
        "clicks": int(rows[0]["clicks"]),
        "impressions": int(rows[0]["impressions"]),
        "keyword": keyword,
    }


@st.cache_data(ttl=3600, show_spinner=False)
def gsc_keyword_position_daily(keyword: str, start: date, end: date) -> dict:
    """Daily avg GSC position for `keyword` in [start, end]. Returns daily series + impression-weighted window avg.

    End date is clamped to today-3d (GSC's data lag). Returns empty if window is fully inside the lag.
    """
    from gsc_client import SITE_URL, get_client

    max_end = date.today() - timedelta(days=3)
    eff_end = min(end, max_end)
    if start > eff_end:
        return {"daily": [], "avg_position": None, "clicks": 0, "impressions": 0, "keyword": keyword}

    resp = get_client().searchanalytics().query(
        siteUrl=SITE_URL,
        body={
            "startDate": str(start),
            "endDate": str(eff_end),
            "dimensions": ["date"],
            "rowLimit": 25000,
            "dimensionFilterGroups": [{
                "filters": [{
                    "dimension": "query",
                    "operator": "equals",
                    "expression": keyword,
                }],
            }],
        },
    ).execute()
    rows = resp.get("rows", [])
    if not rows:
        return {"daily": [], "avg_position": None, "clicks": 0, "impressions": 0, "keyword": keyword}

    daily = [
        {
            "date": r["keys"][0],
            "position": r["position"],
            "clicks": int(r["clicks"]),
            "impressions": int(r["impressions"]),
        }
        for r in rows
    ]
    total_imps = sum(d["impressions"] for d in daily)
    total_clicks = sum(d["clicks"] for d in daily)
    avg = (sum(d["position"] * d["impressions"] for d in daily) / total_imps) if total_imps else None
    return {
        "daily": daily,
        "avg_position": avg,
        "clicks": total_clicks,
        "impressions": total_imps,
        "keyword": keyword,
    }


def _ga4_flow_report(date_ranges: list[tuple[date, date]], page_expr, events: Optional[list[str]] = None,
                     daily: bool = False) -> list[dict]:
    """One light Flow query: users by first-user channel (plus date when `daily`, plus eventName when
    `events`) for the sessions whose landing page matches `page_expr` (a flow_model rule tree compiled
    into the dimension filter, so GA4 never has to return the page-level report). Up to 4 date ranges per
    request; rows carry `dateRange` ("date_range_0"...) when more than one is asked for.
    The one place that still asks GA4 for `totalUsers`: every page rule requires a real landing page
    (flow_model.WEB), which the email pixel never has, so this counts website visitors only (79,670
    against 79,490 active users for Nov 23 to Dec 22, 2026)."""
    from google.analytics.data_v1beta.types import (
        DateRange,
        Dimension,
        Filter,
        FilterExpression,
        FilterExpressionList,
        Metric,
        RunReportRequest,
    )
    from flow_model import CHANNEL_KEY, to_ga4_filter
    from ga4_client import get_client, property_path

    dims = ([ "date"] if daily else []) + [CHANNEL_KEY] + (["eventName"] if events else [])
    exprs = [to_ga4_filter(page_expr)]
    if events:
        exprs.append(FilterExpression(filter=Filter(field_name="eventName", in_list_filter=Filter.InListFilter(values=events))))
    request = RunReportRequest(
        property=property_path(),
        date_ranges=[DateRange(start_date=str(s), end_date=str(e)) for s, e in date_ranges],
        dimensions=[Dimension(name=d) for d in dims],
        metrics=[Metric(name="totalUsers")],
        dimension_filter=FilterExpression(and_group=FilterExpressionList(expressions=exprs)),
        limit=100_000,
    )
    # GA4 answered these with transient 502/503/429s all through 2026-11-13: three tries, 30 s apart.
    for attempt in range(3):
        try:
            resp = get_client().run_report(request, timeout=240)
            break
        except Exception:
            if attempt == 2:
                raise
            time.sleep(30)
    names = dims + (["dateRange"] if len(date_ranges) > 1 else [])
    return [dict(zip(names, [v.value for v in r.dimension_values]), totalUsers=int(r.metric_values[0].value))
            for r in resp.rows]


def ga4_flow_ranges(date_ranges: list[tuple[date, date]]) -> list[dict]:
    """Flow blocks (flow_model.flow_block) for up to 4 date ranges at once: exact unique users per
    (first-touch source, landing-page category) and per outcome. 8 requests in all."""
    from collections import defaultdict

    from flow_model import OUTCOME_EVENTS, PAGE_CATEGORIES, flow_block, fold_sources

    landing: list[dict] = [defaultdict(dict) for _ in date_ranges]
    outcomes: list[dict] = [defaultdict(lambda: defaultdict(dict)) for _ in date_ranges]
    multi = len(date_ranges) > 1
    for page, expr in PAGE_CATEGORIES.items():
        rows = _ga4_flow_report(date_ranges, expr)
        for i in range(len(date_ranges)):
            sel = [r for r in rows if not multi or r["dateRange"] == f"date_range_{i}"]
            landing[i][page] = fold_sources(sel)
        rows = _ga4_flow_report(date_ranges, expr, events=list(OUTCOME_EVENTS))
        for i in range(len(date_ranges)):
            for ev, label in OUTCOME_EVENTS.items():
                sel = [r for r in rows if r["eventName"] == ev and (not multi or r["dateRange"] == f"date_range_{i}")]
                outcomes[i][page][label] = fold_sources(sel)
    return [flow_block(landing[i], outcomes[i]) for i in range(len(date_ranges))]


def ga4_flow_daily(start: date, end: date) -> list[dict]:
    """Daily Flow rows for custom ranges: {date, source, page, users, email_submitted, plus_sign_up}.
    Summing days overcounts a person active on several days, as the other daily series do."""
    from collections import defaultdict

    from flow_model import OUTCOME_EVENTS, PAGE_CATEGORIES, source_group

    acc: dict[tuple[str, str, str], dict] = defaultdict(lambda: {"users": 0, "email_submitted": 0, "plus_sign_up": 0})
    col = {"Submitted Email": "email_submitted", "plus_sign_up": "plus_sign_up"}
    for page, expr in PAGE_CATEGORIES.items():
        for r in _ga4_flow_report([(start, end)], expr, daily=True):
            d = f"{r['date'][:4]}-{r['date'][4:6]}-{r['date'][6:]}"
            acc[(d, source_group(r["firstUserDefaultChannelGroup"]), page)]["users"] += r["totalUsers"]
        for r in _ga4_flow_report([(start, end)], expr, events=list(OUTCOME_EVENTS), daily=True):
            d = f"{r['date'][:4]}-{r['date'][4:6]}-{r['date'][6:]}"
            acc[(d, source_group(r["firstUserDefaultChannelGroup"]), page)][col[r["eventName"]]] += r["totalUsers"]
    return [{"date": d, "source": s, "page": p, **v} for (d, s, p), v in sorted(acc.items())]


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def ga4_modules_finished_by_campaign(start: date, end: date) -> list[dict]:
    """Count of 'Submitted Email' events grouped by sessionCampaignName."""
    from google.analytics.data_v1beta.types import (
        DateRange,
        Dimension,
        Filter,
        FilterExpression,
        Metric,
        OrderBy,
        RunReportRequest,
    )
    from ga4_client import get_client, property_path

    resp = get_client().run_report(RunReportRequest(
        property=property_path(),
        date_ranges=[DateRange(start_date=str(start), end_date=str(end))],
        dimensions=[Dimension(name="sessionCampaignName")],
        metrics=[Metric(name="eventCount")],
        dimension_filter=FilterExpression(
            filter=Filter(field_name="eventName", string_filter=Filter.StringFilter(value="Submitted Email")),
        ),
        order_bys=[OrderBy(metric=OrderBy.MetricOrderBy(metric_name="eventCount"), desc=True)],
        limit=200,
    ))
    return [
        {"campaign": row.dimension_values[0].value or "(not set)", "count": int(row.metric_values[0].value)}
        for row in resp.rows
    ]


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def ga4_modules_finished_by_channel(start: date, end: date) -> list[dict]:
    """Count of 'Submitted Email' events grouped by sessionDefaultChannelGroup."""
    from google.analytics.data_v1beta.types import (
        DateRange,
        Dimension,
        Filter,
        FilterExpression,
        Metric,
        OrderBy,
        RunReportRequest,
    )
    from ga4_client import get_client, property_path

    resp = get_client().run_report(RunReportRequest(
        property=property_path(),
        date_ranges=[DateRange(start_date=str(start), end_date=str(end))],
        dimensions=[Dimension(name="sessionDefaultChannelGroup")],
        metrics=[Metric(name="eventCount")],
        dimension_filter=FilterExpression(
            filter=Filter(field_name="eventName", string_filter=Filter.StringFilter(value="Submitted Email")),
        ),
        order_bys=[OrderBy(metric=OrderBy.MetricOrderBy(metric_name="eventCount"), desc=True)],
    ))
    return [
        {"channel": row.dimension_values[0].value or "(not set)", "count": int(row.metric_values[0].value)}
        for row in resp.rows
    ]


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def ga4_modules_finished_by_channel_daily(start: date, end: date) -> list[dict]:
    """Daily count of 'Submitted Email' events grouped by (date, sessionDefaultChannelGroup).

    Returns rows like [{"date": "YYYY-MM-DD", "channel": "Organic Search", "count": 42}, ...].
    Used by the frontend to aggregate channel breakdowns for any custom date range.
    """
    from google.analytics.data_v1beta.types import (
        DateRange,
        Dimension,
        Filter,
        FilterExpression,
        Metric,
        OrderBy,
        RunReportRequest,
    )
    from ga4_client import get_client, property_path

    resp = get_client().run_report(RunReportRequest(
        property=property_path(),
        date_ranges=[DateRange(start_date=str(start), end_date=str(end))],
        dimensions=[Dimension(name="date"), Dimension(name="sessionDefaultChannelGroup")],
        metrics=[Metric(name="eventCount")],
        dimension_filter=FilterExpression(
            filter=Filter(field_name="eventName", string_filter=Filter.StringFilter(value="Submitted Email")),
        ),
        order_bys=[OrderBy(dimension=OrderBy.DimensionOrderBy(dimension_name="date"))],
        limit=100000,
    ))
    out = []
    for row in resp.rows:
        d = row.dimension_values[0].value  # YYYYMMDD
        out.append({
            "date": f"{d[:4]}-{d[4:6]}-{d[6:8]}",
            "channel": row.dimension_values[1].value or "(not set)",
            "count": int(row.metric_values[0].value),
        })
    return out


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def ga4_modules_finished_by_campaign_daily(start: date, end: date) -> list[dict]:
    """Daily count of 'Submitted Email' events grouped by (date, sessionCampaignName)."""
    from google.analytics.data_v1beta.types import (
        DateRange,
        Dimension,
        Filter,
        FilterExpression,
        Metric,
        OrderBy,
        RunReportRequest,
    )
    from ga4_client import get_client, property_path

    resp = get_client().run_report(RunReportRequest(
        property=property_path(),
        date_ranges=[DateRange(start_date=str(start), end_date=str(end))],
        dimensions=[Dimension(name="date"), Dimension(name="sessionCampaignName")],
        metrics=[Metric(name="eventCount")],
        dimension_filter=FilterExpression(
            filter=Filter(field_name="eventName", string_filter=Filter.StringFilter(value="Submitted Email")),
        ),
        order_bys=[OrderBy(dimension=OrderBy.DimensionOrderBy(dimension_name="date"))],
        limit=100000,
    ))
    out = []
    for row in resp.rows:
        d = row.dimension_values[0].value
        out.append({
            "date": f"{d[:4]}-{d[4:6]}-{d[6:8]}",
            "campaign": row.dimension_values[1].value or "(not set)",
            "count": int(row.metric_values[0].value),
        })
    return out


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def stripe_tip_jar_intents() -> frozenset:
    """Payment intents of every paid tip: the completed Checkout Sessions of TIP_JAR_PAYMENT_LINK."""
    from stripe_client import get_client

    s = get_client()
    sessions = s.checkout.Session.list(payment_link=TIP_JAR_PAYMENT_LINK, status="complete", limit=100)
    return frozenset(
        se.payment_intent for se in sessions.auto_paging_iter()
        if se.payment_intent and se.payment_status == "paid"
    )


def _bucketed_charges(s, start: date, end: date):
    """(charge, revenue category, net cents) for every charge created in [start, end] (UTC days) that
    counts as revenue: the one loop behind the category totals, their daily series and the breakdown
    of "other" (rules in _charge_bucket)."""
    tips = stripe_tip_jar_intents()
    charges = s.Charge.list(
        created={"gte": _date_to_ts(start), "lt": _date_to_ts(end) + 86400}, limit=100, expand=["data.invoice"]
    )
    for ch in charges.auto_paging_iter():
        hit = _charge_bucket(ch, tips)
        if hit is not None:
            yield ch, hit[0], hit[1]


def _charge_day(ch) -> str:
    return datetime.fromtimestamp(ch.created, tz=timezone.utc).date().isoformat()


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def stripe_revenue_by_category_daily(start: date, end: date) -> list[dict]:
    """Daily revenue (USD) per category (see _charge_bucket), net of refunds.

    Same bucketing as stripe_revenue_by_category but with a per-day breakdown. One pass through charges.
    """
    from stripe_client import get_client

    daily: dict[str, dict[str, float]] = defaultdict(lambda: dict.fromkeys(REVENUE_CATEGORIES, 0.0))
    for ch, category, net in _bucketed_charges(get_client(), start, end):
        daily[_charge_day(ch)][category] += net / 100

    # Zero-fill the range so the client gets a complete daily series
    out = []
    cur = start
    while cur <= end:
        di = cur.isoformat()
        b = daily.get(di, dict.fromkeys(REVENUE_CATEGORIES, 0.0))
        out.append({"date": di, **b})
        cur += timedelta(days=1)
    return out


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def stripe_charges_daily_by_amounts(
    start: date,
    end: date,
    amounts_cents: tuple[int, ...],
    exclude_subscriptions: bool = False,
) -> dict:
    """Total + per-day count of successful charges whose `amount` matches any target (in cents).

    When `exclude_subscriptions=True`, charges that came from a subscription invoice are
    skipped. Detection uses two signals (either is sufficient):
      - The expanded `invoice` field is set (means the charge originated from an invoice).
      - The charge `description` starts with "Subscription" (matches Stripe's auto-generated
        descriptions like "Subscription update").
    """
    from stripe_client import get_client

    s = get_client()
    start_ts = _date_to_ts(start)
    end_ts = _date_to_ts(end) + 86400
    targets = set(amounts_cents)

    list_kwargs = {"created": {"gte": start_ts, "lt": end_ts}, "limit": 100}
    if exclude_subscriptions:
        list_kwargs["expand"] = ["data.invoice"]

    daily: dict[str, int] = defaultdict(int)
    total = 0
    for ch in s.Charge.list(**list_kwargs).auto_paging_iter():
        if ch.status != "succeeded":
            continue
        if (ch.amount or 0) not in targets:
            continue
        if exclude_subscriptions:
            if getattr(ch, "invoice", None):
                continue
            desc = (getattr(ch, "description", "") or "").lower().strip()
            if desc.startswith("subscription"):
                continue
        d = datetime.fromtimestamp(ch.created, tz=timezone.utc).date().isoformat()
        daily[d] += 1
        total += 1

    rows = []
    cur = start
    while cur <= end:
        di = cur.isoformat()
        rows.append({"date": di, "count": daily.get(di, 0)})
        cur += timedelta(days=1)
    return {"total": total, "daily": rows}


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def stripe_revenue_by_category(start: date, end: date) -> dict:
    """Single-pass bucketing of successful charge revenue (USD) in [start, end] into
    subscriptions / pdf / cognitive / tips / other (rules in _charge_bucket), net of refunds and
    without the payments a manual revenue line already counts (MANUAL_REVENUE_CHARGE_IDS)."""
    from stripe_client import get_client

    cents = dict.fromkeys(REVENUE_CATEGORIES, 0)
    for _ch, category, net in _bucketed_charges(get_client(), start, end):
        cents[category] += net
    return {category: c / 100 for category, c in cents.items()}


def _other_revenue_label(product_names: list[str]) -> str:
    """The fixed label of an "other" charge, from the product names of its Checkout Session."""
    text = " | ".join(product_names).lower()
    for needle, label in OTHER_REVENUE_LABELS:
        if needle in text:
            return label
    return OTHER_REVENUE_UNNAMED


def _charge_product_names(s, ch) -> list[str]:
    """Product names on the Checkout Session(s) that produced this charge; [] when it has none."""
    intent = getattr(ch, "payment_intent", None)
    if not intent:
        return []
    names = []
    for se in s.checkout.Session.list(payment_intent=intent, limit=5).auto_paging_iter():
        for item in s.checkout.Session.list_line_items(se.id, limit=20).auto_paging_iter():
            names.append(getattr(item, "description", "") or "")
    return names


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def stripe_other_revenue_daily(start: date, end: date) -> list[dict]:
    """What the "other" category of stripe_revenue_by_category is made of: one row per day and
    label, [{"date", "label", "amount" (USD, net of refunds), "count"}], oldest first. Days without
    such a charge have no row; the amounts add up to the "other" total of the same range.

    Two extra Stripe calls per "other" charge (its Checkout Session and line items); there are a few
    dozen of those a year.
    """
    from stripe_client import get_client

    s = get_client()
    cents: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    for ch, category, net in _bucketed_charges(s, start, end):
        if category != "other":
            continue
        cell = cents[(_charge_day(ch), _other_revenue_label(_charge_product_names(s, ch)))]
        cell[0] += net
        cell[1] += 1
    return [
        {"date": day, "label": label, "amount": c / 100, "count": n}
        for (day, label), (c, n) in sorted(cents.items())
    ]


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def stripe_revenue_by_product(start: date, end: date) -> list[dict]:
    """Sum invoice line items by product over the date range."""
    from stripe_client import get_client

    s = get_client()
    start_ts = _date_to_ts(start)
    end_ts = _date_to_ts(end) + 86400

    # Group by line item description (e.g. "Clearer Thinking Plus - Navigator").
    # Stripe's invoice line items have inconsistent price.product population across
    # SDK versions, but the description field is reliably present and human-readable.
    import re

    by_label: dict[str, float] = defaultdict(float)
    for inv in s.Invoice.list(
        created={"gte": start_ts, "lt": end_ts},
        limit=100,
        status="paid",
    ).auto_paging_iter():
        for line in inv.lines.auto_paging_iter():
            desc = getattr(line, "description", None) or "(unlabeled)"
            # Normalize to just the product name. Stripe descriptions are like:
            #   "1 × Clearer Thinking Plus - Navigator (at $99.00 / month)"
            # Strip leading "N × " quantity prefix and trailing "(at $... / interval)" pricing suffix.
            label = re.sub(r"^\d+\s*[×x]\s*", "", desc)
            label = re.sub(r"\s*\(at\s+\$.+?\)\s*$", "", label).strip() or desc
            line_amt = getattr(line, "amount", None) or 0
            if line_amt > 0:  # skip $0 lines (proration credits, etc.)
                by_label[label] += line_amt / 100

    out = [{"product": k, "revenue": round(v, 2)} for k, v in by_label.items()]
    out.sort(key=lambda r: r["revenue"], reverse=True)
    return out


# =============================================================================
# Google Ads
# =============================================================================
@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def google_ads_metrics(start: date, end: date) -> dict:
    try:
        from google_ads_client import CUSTOMER_ID, get_client

        svc = get_client().get_service("GoogleAdsService")
        query = f"""
            SELECT
              segments.date,
              metrics.cost_micros,
              metrics.impressions,
              metrics.clicks,
              metrics.conversions
            FROM customer
            WHERE segments.date BETWEEN '{start}' AND '{end}'
        """
        cost = 0.0
        impr = 0
        clicks = 0
        conv = 0.0
        daily: dict[str, dict] = defaultdict(lambda: {"spend": 0.0, "impressions": 0, "clicks": 0, "conversions": 0.0})
        for batch in svc.search_stream(customer_id=CUSTOMER_ID, query=query):
            for row in batch.results:
                d_cost = row.metrics.cost_micros / 1_000_000
                cost += d_cost
                impr += row.metrics.impressions
                clicks += row.metrics.clicks
                conv += row.metrics.conversions
                d = row.segments.date
                daily[d]["spend"] += d_cost
                daily[d]["impressions"] += row.metrics.impressions
                daily[d]["clicks"] += row.metrics.clicks
                daily[d]["conversions"] += row.metrics.conversions

        return {
            "spend_usd": cost,
            "impressions": impr,
            "clicks": clicks,
            "conversions": conv,
            "daily": [{"date": d, **v} for d, v in sorted(daily.items())],
            "error": None,
        }
    except Exception as e:
        return {"spend_usd": 0, "impressions": 0, "clicks": 0, "conversions": 0, "daily": [], "error": str(e)}


# =============================================================================
# beehiiv (direct REST API)
# =============================================================================
BEEHIIV_BASE = "https://api.beehiiv.com/v2"


def _beehiiv_get(url: str, **kwargs):
    """requests.get with an explicit timeout and a short retry on transient connection errors.

    Without a timeout, a degraded/flaky connection (seen in practice as SSLEOFError against
    beehiiv) can hang a call indefinitely instead of failing fast — which stalls the whole
    weekly_advisor.py run with no error surfaced, since a hang isn't an exception _safe() can
    catch. beehiiv's cursor-paginated endpoints (subscriptions, posts) make many sequential
    requests in a loop, which is exactly the pattern that triggers this.

    HTTP 429 (beehiiv rate limit, seen on the weekly run when the snapshot refresh and the
    report hit the API back to back) and transient 5xx responses are also retried with
    exponential backoff, honouring Retry-After when beehiiv sends one. After the last
    attempt the response is returned as-is so callers' raise_for_status() still surfaces it.
    """
    kwargs.setdefault("timeout", (10, 30))  # (connect, read) seconds
    resp = None
    for attempt in range(BEEHIIV_MAX_ATTEMPTS):
        last = attempt == BEEHIIV_MAX_ATTEMPTS - 1
        try:
            resp = requests.get(url, **kwargs)
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
            if last:
                raise
            time.sleep(1.5 * (attempt + 1))
            continue
        if resp.status_code not in BEEHIIV_RETRY_STATUSES or last:
            return resp
        time.sleep(_beehiiv_backoff_seconds(resp, attempt))
    return resp


BEEHIIV_MAX_ATTEMPTS = 5
BEEHIIV_RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
BEEHIIV_MAX_BACKOFF_SECONDS = 60.0


def _beehiiv_backoff_seconds(resp, attempt: int) -> float:
    """Seconds to wait before retrying `resp`: Retry-After (seconds) if beehiiv sent a usable
    one, else 2, 4, 8, 16... capped at BEEHIIV_MAX_BACKOFF_SECONDS."""
    retry_after = (getattr(resp, "headers", None) or {}).get("Retry-After")
    try:
        wait = float(retry_after)
    except (TypeError, ValueError):
        wait = 2.0 * (2 ** attempt)
    return max(0.0, min(wait, BEEHIIV_MAX_BACKOFF_SECONDS))


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def beehiiv_metrics(start: date, end: date) -> dict:
    api_key = os.getenv("BEEHIIV_API_KEY", "").strip()
    pub_id = os.getenv("BEEHIIV_PUB_CLEARER_THINKING", "").strip()

    if not api_key:
        return {"error": "BEEHIIV_API_KEY not set in .env. See https://app.beehiiv.com/settings/integrations/api"}
    if not pub_id:
        return {"error": "BEEHIIV_PUB_CLEARER_THINKING not set in .env"}

    headers = {"Authorization": f"Bearer {api_key}", "Accept": "application/json"}

    # ---- Total active subscribers (current state) ----
    r = _beehiiv_get(f"{BEEHIIV_BASE}/publications/{pub_id}", headers=headers, params={"expand[]": "stats"})
    if r.status_code == 401:
        return {"error": "BEEHIIV_API_KEY rejected (401). Regenerate the key in beehiiv settings."}
    r.raise_for_status()
    pub_data = r.json().get("data", {})
    pub_stats = pub_data.get("stats", {})
    total_subs = pub_stats.get("active_subscriptions") or pub_stats.get("active_subscribers") or 0

    # ---- List posts in date range ----
    posts = []
    page = 1
    while True:
        r = _beehiiv_get(
            f"{BEEHIIV_BASE}/publications/{pub_id}/posts",
            headers=headers,
            params={"page": page, "limit": 100, "expand[]": "stats", "platform": "email", "status": "confirmed"},
        )
        r.raise_for_status()
        data = r.json()
        posts.extend(data.get("data", []))
        if page >= data.get("total_pages", 1):
            break
        page += 1

    # Filter to date range
    in_range = []
    for p in posts:
        ts = p.get("publish_date")
        if isinstance(ts, int):
            d = datetime.fromtimestamp(ts, tz=timezone.utc).date()
        elif isinstance(ts, str):
            try:
                d = datetime.fromisoformat(ts.replace("Z", "+00:00")).date()
            except ValueError:
                continue
        else:
            continue
        if start <= d <= end:
            in_range.append({**p, "_date": d})

    # Aggregate per-post stats
    emails_sent = 0
    opens = 0
    clicks = 0
    unsubs = 0
    per_campaign: list[dict] = []
    for p in in_range:
        s = p.get("stats", {}) or {}
        em = s.get("email", {}) or {}
        sent = em.get("recipients", 0) or 0
        op = em.get("opens", 0) or 0
        cl = em.get("clicks", 0) or 0
        un = em.get("unsubscribes", 0) or 0
        emails_sent += sent
        opens += op
        clicks += cl
        unsubs += un
        per_campaign.append({
            "title": p.get("title", "(untitled)"),
            "date": p["_date"].isoformat(),
            "sent": sent,
            "opens": op,
            "clicks": cl,
            "open_rate": (op / sent) if sent else 0,
            "click_rate": (cl / sent) if sent else 0,
            "unsubs": un,
        })
    per_campaign.sort(key=lambda r: r["date"], reverse=True)

    # ---- New subs in window: the same daily count the dashboard and the letter use ----
    # (Until 2026-11-22 this asked /publications/{id}?expand[]=stats&stats_period=... for a
    # "subscriptions" field. beehiiv ignores stats_period and returns no such field, so it was
    # always 0, silently; the advisor's reply tools and the task bot repeated that 0.)
    period_used = "daily"
    new_subs_block = beehiiv_daily_new_subscribers(start, end)
    new_subs = new_subs_block.get("total", 0) if not new_subs_block.get("error") else 0

    open_rate = (opens / emails_sent) if emails_sent else 0
    click_rate = (clicks / emails_sent) if emails_sent else 0
    unsub_rate = (unsubs / emails_sent) if emails_sent else 0

    return {
        "error": None,
        "total_subscribers": int(total_subs),
        "new_subscribers": int(new_subs),
        "campaigns_count": len(in_range),
        "emails_sent": emails_sent,
        "email_opens": opens,
        "email_clicks": clicks,
        "open_rate": open_rate,
        "click_rate": click_rate,
        "unsubscribes": unsubs,
        "unsubscribe_rate": unsub_rate,
        "engaged_readers": int(total_subs * open_rate),
        "opens_per_campaign": int(opens / len(in_range)) if in_range else 0,
        "per_campaign": per_campaign,
        "period_used_for_new_subs": period_used,  # surfaced so the UI can show a footnote
    }


# Earliest day we page beehiiv subscriptions back to. Must be <= the earliest start any
# window asks for (the 90d prior-period start and the Jan-1 daily window). Paged once,
# cached, then sliced — so all windows reuse a single pass.
NEW_SUBS_FLOOR = date(2025, 12, 1)
# Incremental cache of daily new-signup counts, committed next to the dashboard snapshot so
# each CI run only walks the newest records instead of ~300k (which blew the 25-minute job
# timeout after the Aug 2026 imports). Regenerate from scratch by deleting the file.
NEW_SUBS_CACHE = Path(__file__).parent / "frontend" / "public" / "beehiiv_new_subs_cache.json"
# beehiiv labels bulk-imported subscribers utm_channel="import"; they are not new signups.
IMPORT_CHANNEL = "import"
REWALK_DAYS = 2  # re-count the most recent days each run (late arrivals, partial days)


def _is_import(sub: dict) -> bool:
    return (sub.get("utm_channel") or "").lower() == IMPORT_CHANNEL


from beehiiv_walk import created_ts as _sub_created_ts  # noqa: E402  (one source for reading `created`)


def _load_new_subs_cache() -> Optional[dict]:
    try:
        cache = json.loads(NEW_SUBS_CACHE.read_text())
    except (OSError, ValueError):
        return None
    if cache.get("floor") != NEW_SUBS_FLOOR.isoformat() or not cache.get("complete_through"):
        return None
    return cache


def _rewalk_start(cache: Optional[dict]) -> date:
    """Oldest day to re-count this run: the floor on a cold start, otherwise the last
    REWALK_DAYS days of the cache (so partial days and late arrivals get corrected)."""
    if not cache:
        return NEW_SUBS_FLOOR
    return max(NEW_SUBS_FLOOR, date.fromisoformat(cache["complete_through"]) - timedelta(days=REWALK_DAYS - 1))


def _merge_new_subs(cache: Optional[dict], fresh: dict, rewalk_from: date) -> dict:
    """Cached counts for days before rewalk_from, fresh counts from rewalk_from onward."""
    cutoff = rewalk_from.isoformat()
    merged = {d: c for d, c in ((cache or {}).get("daily") or {}).items() if d < cutoff}
    merged.update({d: c for d, c in fresh.items() if d >= cutoff})
    return merged


def _beehiiv_get_page(url: str, **kwargs):
    """_beehiiv_get plus retries on rate limiting / server errors. A long cursor walk makes
    thousands of sequential calls, so one transient 429 or 502 must not abort the whole thing
    (that is exactly what happened when several walkers ran at once)."""
    for attempt in range(6):
        r = _beehiiv_get(url, **kwargs)
        if r.status_code not in (429, 500, 502, 503, 504):
            return r
        retry_after = r.headers.get("Retry-After")
        wait = float(retry_after) if retry_after and retry_after.isdigit() else 5.0 * (attempt + 1)
        time.sleep(min(wait, 60))
    return r


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def _beehiiv_new_subs_by_day() -> dict:
    """Daily counts of genuinely new beehiiv subscriptions (imports excluded) since NEW_SUBS_FLOOR.

    Cursor-pages the subscription list sorted `created desc` (offset pagination is capped at
    10k) and stops once a full page predates the re-walk start; with a warm cache that is a
    handful of pages. Returns {"daily": {iso_date: count}, "capped": bool, "error": str|None}.
    """
    api_key = os.getenv("BEEHIIV_API_KEY", "").strip()
    pub_id = os.getenv("BEEHIIV_PUB_CLEARER_THINKING", "").strip()
    if not api_key or not pub_id:
        return {"daily": {}, "capped": True, "error": "BEEHIIV_API_KEY missing"}

    cache = _load_new_subs_cache()
    rewalk_from = _rewalk_start(cache)
    stop_ts = _date_to_ts(rewalk_from)
    headers = {"Authorization": f"Bearer {api_key}"}

    daily: dict[str, int] = defaultdict(int)
    seen_ids: set = set()
    cursor = ""
    capped = False
    pages = 0
    PAGE_CAP = 6000  # safety ceiling (~600k records)
    while True:
        if pages >= PAGE_CAP:
            capped = True
            break
        r = _beehiiv_get_page(
            f"{BEEHIIV_BASE}/publications/{pub_id}/subscriptions",
            headers=headers,
            params={"limit": 100, "order_by": "created", "direction": "desc", "cursor": cursor},
        )
        if r.status_code != 200:
            print(f"[warn] beehiiv subscriptions page {pages} failed with HTTP {r.status_code}; "
                  f"new-subs counts capped at what was walked")
            capped = True
            break
        body = r.json()
        subs = body.get("data", [])
        if not subs:
            break
        pages += 1

        all_below_start = True
        for sub in subs:
            sid = sub.get("id")
            if sid in seen_ids:
                continue
            seen_ids.add(sid)
            ts = _sub_created_ts(sub)
            if ts is None or ts < stop_ts:
                continue
            all_below_start = False
            if _is_import(sub):
                continue
            daily[datetime.fromtimestamp(ts, tz=timezone.utc).date().isoformat()] += 1

        # Sorted created desc: once a whole page predates the start, everything after is older.
        if all_below_start or not body.get("has_more"):
            break
        cursor = body.get("next_cursor") or ""
        if not cursor:
            break

    merged = _merge_new_subs(cache, dict(daily), rewalk_from)
    if not capped:
        try:
            NEW_SUBS_CACHE.parent.mkdir(parents=True, exist_ok=True)
            NEW_SUBS_CACHE.write_text(json.dumps({
                "floor": NEW_SUBS_FLOOR.isoformat(),
                "complete_through": (datetime.now(timezone.utc).date() - timedelta(days=1)).isoformat(),
                "updated_at": datetime.now(timezone.utc).isoformat(),
                "excludes": f"utm_channel={IMPORT_CHANNEL}",
                "daily": dict(sorted(merged.items())),
            }, indent=0))
        except OSError as e:
            print(f"[warn] could not write {NEW_SUBS_CACHE}: {e}")
    return {"daily": merged, "capped": capped, "error": None}


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def beehiiv_daily_new_subscribers(start: date, end: date) -> dict:
    """Daily count of new beehiiv subscriptions created in [start, end].

    Slices the cached full pass (`_beehiiv_new_subs_by_day`), so it's accurate beyond the old
    10k offset-pagination cap.
    """
    full = _beehiiv_new_subs_by_day()
    daily = full["daily"]
    rows = []
    total = 0
    cur = start
    while cur <= end:
        di = cur.isoformat()
        c = daily.get(di, 0)
        rows.append({"date": di, "count": c})
        total += c
        cur += timedelta(days=1)
    # Only flag capped if pagination actually truncated, or the window reaches before our floor.
    capped = bool(full.get("capped")) or start < NEW_SUBS_FLOOR
    return {"total": total, "daily": rows, "error": full.get("error"), "capped": capped}


# Engaged subscribers, Igor's definition of 2027-01-01: active, on the list for 60 days or more, and
# two or more newsletter emails opened in the past 60 days. It is a dynamic segment in beehiiv with
# this exact name (rule: status = 'active' AND signup_date <= NOW() - INTERVAL '2 months' AND
# unique_opens(within: '2 months', sendable_type: 'post') >= 2); renaming it there breaks the lookup.
# It replaced "Engaged Reades - Open > 40%" (all-time open rate above 40%), which is paused in beehiiv.
ENGAGED_SEGMENT = "Engaged subscribers: 2+ opens in 60 days"


@st.cache_data(ttl=3600, show_spinner=False)  # segments don't change minute-to-minute
def beehiiv_engaged_readers() -> dict:
    """Member count of the beehiiv segment ENGAGED_SEGMENT, with the time beehiiv last counted it."""
    api_key = os.getenv("BEEHIIV_API_KEY", "").strip()
    pub_id = os.getenv("BEEHIIV_PUB_CLEARER_THINKING", "").strip()
    if not api_key or not pub_id:
        return {"engaged": 0, "segment_name": None, "error": "BEEHIIV_API_KEY missing"}

    headers = {"Authorization": f"Bearer {api_key}"}
    page = 1
    while True:
        r = _beehiiv_get(
            f"{BEEHIIV_BASE}/publications/{pub_id}/segments",
            headers=headers,
            params={"limit": 100, "page": page},
        )
        if r.status_code != 200:
            return {"engaged": 0, "segment_name": None, "error": f"HTTP {r.status_code}"}
        data = r.json()
        found = engaged_segment_row(data.get("data", []))
        if found:
            return found
        if page >= data.get("total_pages", 1):
            break
        page += 1

    return {"engaged": 0, "segment_name": None, "error": f"Segment '{ENGAGED_SEGMENT}' not found"}


def engaged_segment_row(segments: list, name: str = ENGAGED_SEGMENT) -> Optional[dict]:
    """The engaged-readers block for the segment called `name` in one page of beehiiv's segment
    list (case and outer spaces ignored), or None when the page does not hold it."""
    for seg in segments:
        if (seg.get("name") or "").strip().lower() == name.strip().lower():
            return {
                "engaged": int(seg.get("total_results", 0) or 0),
                "segment_name": seg.get("name"),
                "last_calculated": seg.get("last_calculated"),
                "error": None,
            }
    return None


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def beehiiv_avg_unique_opens_per_campaign(window_days: int = 90, fresh_days: int = 3,
                                          min_recipients: int = 100_000, today: Optional[date] = None) -> dict:
    """Average unique email opens per REGULAR EDITION over the last `window_days`: One Helpful Idea and
    the main article newsletter only. Powers the 'Average Unique Opens Per Campaign' goal.

    An edition is every send on one US Eastern day summed (segment splits, A/B variants, sending-domain
    splits), after dropping per post the test sends and anything under 20k recipients, and our own promos
    (tool launches, workshop invitations and reminders, coaching blasts, the Monthly Debrief) by subject or
    internal title. An edition then counts when it reached at least `min_recipients`, opened at 15%+ (a
    re-send to dormant readers opens under 10%) and is at least `fresh_days` old (opens still accruing).
    Rules and grouping: newsletter_editions.py (shared with the sponsorship price sheet).
    """
    api_key = os.getenv("BEEHIIV_API_KEY", "").strip()
    pub_id = os.getenv("BEEHIIV_PUB_CLEARER_THINKING", "").strip()
    empty = {"avg_unique_opens": 0, "campaigns_count": 0, "window_days": window_days, "min_recipients": min_recipients}
    if not api_key or not pub_id:
        return {**empty, "error": "BEEHIIV_API_KEY missing"}

    today = today or date.today()
    floor_ts = datetime(today.year, today.month, today.day, tzinfo=timezone.utc).timestamp() - (window_days + 2) * 86400
    headers = {"Authorization": f"Bearer {api_key}", "Accept": "application/json"}
    posts: list[dict] = []
    page = 1
    while True:
        # status only: adding platform=email to an order_by query made beehiiv drop recent posts (2026-11-02).
        r = _beehiiv_get(
            f"{BEEHIIV_BASE}/publications/{pub_id}/posts",
            headers=headers,
            params={"page": page, "limit": 100, "expand[]": "stats", "status": "confirmed",
                    "order_by": "publish_date", "direction": "desc"},
        )
        if r.status_code != 200:
            return {**empty, "error": f"HTTP {r.status_code}"}
        data = r.json()
        batch = data.get("data", [])
        posts.extend(batch)
        oldest = min([p.get("publish_date") or 10**12 for p in batch] or [0])
        if page >= data.get("total_pages", 1) or oldest < floor_ts:
            break
        page += 1

    from newsletter_editions import average_unique_opens, post_rows

    return average_unique_opens(post_rows(posts), today, window_days=window_days, fresh_days=fresh_days,
                                min_recipients=min_recipients)


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def beehiiv_daily_rates(start: date, end: date) -> list[dict]:
    """Daily aggregated email rates (open / click / unsubscribe) computed from posts in the window."""
    api_key = os.getenv("BEEHIIV_API_KEY", "").strip()
    pub_id = os.getenv("BEEHIIV_PUB_CLEARER_THINKING", "").strip()
    if not api_key or not pub_id:
        return []

    headers = {"Authorization": f"Bearer {api_key}"}
    posts = []
    page = 1
    while True:
        r = _beehiiv_get(
            f"{BEEHIIV_BASE}/publications/{pub_id}/posts",
            headers=headers,
            params={"page": page, "limit": 100, "expand[]": "stats", "platform": "email", "status": "confirmed"},
        )
        if r.status_code != 200:
            return []
        data = r.json()
        posts.extend(data.get("data", []))
        if page >= data.get("total_pages", 1):
            break
        page += 1

    by_day: dict[str, dict[str, int]] = {}
    for p in posts:
        ts = p.get("publish_date")
        d: Optional[date] = None
        if isinstance(ts, int):
            d = datetime.fromtimestamp(ts, tz=timezone.utc).date()
        elif isinstance(ts, str):
            try:
                d = datetime.fromisoformat(ts.replace("Z", "+00:00")).date()
            except ValueError:
                pass
        if d is None or not (start <= d <= end):
            continue
        em = (p.get("stats", {}) or {}).get("email", {}) or {}
        sent = em.get("recipients", 0) or 0
        opens = em.get("opens", 0) or 0
        clicks = em.get("clicks", 0) or 0
        unsubs = em.get("unsubscribes", 0) or 0
        di = d.isoformat()
        bucket = by_day.setdefault(di, {"sent": 0, "opens": 0, "clicks": 0, "unsubs": 0})
        bucket["sent"] += sent
        bucket["opens"] += opens
        bucket["clicks"] += clicks
        bucket["unsubs"] += unsubs

    out = []
    for di in sorted(by_day):
        b = by_day[di]
        sent = b["sent"]
        out.append({
            "date": di,
            "open_rate": (b["opens"] / sent) if sent else 0,
            "click_rate": (b["clicks"] / sent) if sent else 0,
            "unsubscribe_rate": (b["unsubs"] / sent) if sent else 0,
        })
    return out
