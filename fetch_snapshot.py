"""Generate frontend/public/snapshot.json with current dashboard data.

Run locally:  python fetch_snapshot.py
On CI:        .github/workflows/fetch-snapshot.yml runs this every 30 minutes.

The snapshot pre-computes the 7d / 30d / 90d ranges plus prior periods for variance.
All fetches are wrapped so a single API failure doesn't kill the snapshot.
"""
from __future__ import annotations

import concurrent.futures
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).parent


def _materialize_ci_secrets() -> None:
    """On CI, OAuth JSON blobs come in as env vars. Write them to ./secrets/ so the existing clients find them."""
    blobs = {
        "OAUTH_CLIENT_JSON": ROOT / "secrets" / "oauth-client.json",
        "GOOGLE_TOKEN_JSON": ROOT / "secrets" / "ga4-token.json",
    }
    for env_var, target in blobs.items():
        blob = os.environ.get(env_var, "").strip()
        if not blob:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(blob)


_materialize_ci_secrets()

# Imports happen after secret materialization so client modules see the files at import time.
from data_layer import (  # noqa: E402
    beehiiv_avg_unique_opens_per_campaign,
    ga4_flow_daily,
    ga4_flow_ranges,
    beehiiv_daily_new_subscribers,
    beehiiv_daily_rates,
    beehiiv_engaged_readers,
    beehiiv_metrics,
    ga4_audience_metrics,
    ga4_daily_users_and_events,
    ga4_modules_finished_by_campaign,
    ga4_modules_finished_by_campaign_daily,
    ga4_funnel_by_page_daily,
    ga4_modules_finished_by_channel,
    ga4_modules_finished_by_channel_daily,
    google_ads_metrics,
    gsc_keyword_position,
    gsc_keyword_position_daily,
    stripe_active_subscriber_count,
    stripe_charges_daily_by_amounts,
    stripe_current_mrr,
    stripe_metrics,
    stripe_mrr_history,
    stripe_new_subscribers_daily,
    stripe_new_subscribers_monthly,
    stripe_other_revenue_daily,
    stripe_revenue_by_category,
    stripe_revenue_by_category_daily,
)
from goals import GOAL_YEAR, goal_year_days  # noqa: E402

OUT = ROOT / "frontend" / "public" / "snapshot.json"

PRESETS = {"7d": 7, "30d": 30, "90d": 90}
# Earliest day the daily-granular series go back to. Bounds how far the Custom date filter can reach.
DAILY_WINDOW_FLOOR = date(2026, 1, 1)
COG_AMOUNTS = (3500, 1750)
PERSONALITY_AMOUNTS = (900,)

# Manually-tracked (non-Stripe) revenue lines. Single source of truth: dashboard.py and
# weekly_advisor.py import these. After editing, the snapshot cron picks the change up on its
# next run; to publish immediately, rewrite the manual_revenue block in snapshot.json via
# manual_revenue_block() and push.
# MANUAL_REVENUE holds the lines of 2026 and is what the Monetization table shows. Money earned in
# 2027 goes in MANUAL_REVENUE_2027: the revenue goal of a year counts that year's lines only
# (manual_revenue_total).
# A sponsor or an affiliate partner that pays through Stripe must also be listed in
# data_layer.MANUAL_REVENUE_CHARGE_IDS, or the payment is counted twice (here and in the Stripe
# "Other" line / gross revenue).
MANUAL_REVENUE_LAST_UPDATED = "2026-12-29"
MANUAL_REVENUE: dict[str, list[tuple[str, float]]] = {
    "MLA": [("ACE", 2_500.00), ("FarmKind", 2_500.00), ("Hive", 2_500.00)],
    # Overcome: commission on the courses promoted to our readers. Igor's figure of 2026-12-29:
    # 6 sales x EUR 600 = EUR 3,600, converted at that day's ECB reference rate (1 EUR = 1.0662 USD).
    # Not invoiced or paid yet.
    "Affiliates": [
        ("Kitted Decks", 350.00),
        ("Reconstellation", 500.00),
        ("Overcome courses, 6 x EUR 600 at 1.0662 USD per EUR", 3_838.32),
    ],
    # One line for every newsletter, podcast and YouTube sponsorship deal of 2026 (Igor, 2026-11-13:
    # no row per sponsor), in three parts since 2026-12-29:
    # 1. the deals from before the giving season, $6,600: two 80,000 Hours newsletter placements
    #    $2,500 + $1,800, Game Over $1,500 (the one payment received, through Stripe), ACE podcast
    #    $800. Igor settled the first two figures on 2026-12-29; they were booked at $4,200 and
    #    $3,000 before;
    # 2. the two flat fees of October and November, $1,500 each, both paid through Stripe;
    # 3. the giving-season deals billed after the fact per 1,000 impressions, for the six sponsored
    #    editions sent Nov 14 to Dec 24: each deal's rate x beehiiv TOTAL opens of its edition
    #    (Igor's definition of an impression, 2026-12-29; sends of one edition summed), held to the
    #    deal's cap, with the opens as read on 2026-12-29. None of these is invoiced yet, opens keep
    #    growing for a few weeks, and podcast downloads and YouTube views are not counted.
    # This replaced the round "$16,000 + approx. $35,000" of 2026-11-13, which counted three deals
    # ($8,000) in both figures and included a sponsor week that has not run yet.
    "Content Sponsorships": [
        ("Deals before the giving season", 6_600.00),
        ("Flat fees, Oct and Nov", 3_000.00),
        ("Six giving-season editions at their CPM on total opens, read 2026-12-29", 25_108.24),
    ],
    # Beehiiv Ad Network = 2026 year to date from beehiiv's own ledger (Monetize > Ad Network): the
    # paid-out total plus placements that ran but still await payout. The money moves through a
    # Stripe Express account that belongs to beehiiv's platform, so our own Stripe account never
    # shows it. 2026-12-29: 18 placements paid (Mar 27 to Nov 25) + 3 awaiting the Jan 20 payout
    # (Dec 2, 16 and 23).
    "Beehiiv Ad Network": [("Beehiiv, paid out", 2_168.93), ("Beehiiv, pending payout", 347.28)],
}

# The same lines for money earned in 2027 (none yet on 2027-01-01).
MANUAL_REVENUE_2027: dict[str, list[tuple[str, float]]] = {label: [] for label in MANUAL_REVENUE}
MANUAL_REVENUE_BY_YEAR = {2026: MANUAL_REVENUE, 2027: MANUAL_REVENUE_2027}


def manual_revenue_total(year: int) -> float:
    """Non-Stripe revenue entered by hand for one year (0 for a year with no lines)."""
    return round(sum(amount for items in MANUAL_REVENUE_BY_YEAR.get(year, {}).values() for _, amount in items), 2)


def manual_revenue_block() -> dict:
    """The snapshot's manual_revenue section, built from MANUAL_REVENUE."""
    return {
        "last_updated": MANUAL_REVENUE_LAST_UPDATED,
        "lines": {
            label: [{"source": src, "amount": amt} for src, amt in items]
            for label, items in MANUAL_REVENUE.items()
        },
        "totals_by_year": {str(year): manual_revenue_total(year) for year in MANUAL_REVENUE_BY_YEAR},
    }


def revenue_year_to_date(day: date, year: int = GOAL_YEAR) -> dict:
    """What counts toward the revenue goal on `day`: Stripe gross charges of the goal year up to that
    day (without the payments a manual line already counts) plus that year's manual lines. The one
    source of that figure for the Vercel dashboard, the Streamlit dashboard and the Friday letter.

    The year is the goals' year, never the year of `day` (goals.goal_year_days has the reason): a
    day before it begins counts nothing, a day after it ends counts the whole year."""
    days = goal_year_days(day, year)
    stripe = float(stripe_metrics(*days)["gross_usd"]) if days else 0.0
    return {"year": year, "stripe_gross_usd": round(stripe, 2),
            "manual_usd": manual_revenue_total(year) if days else 0.0, "error": None}


def _safe(fn, *args, **kwargs):
    """Run fn; on failure log + return {"error": str}. Keeps one broken API from killing the snapshot."""
    try:
        return fn(*args, **kwargs)
    except Exception as e:
        print(f"[warn] {fn.__name__} failed: {e}", file=sys.stderr)
        return {"error": str(e)}


def fetch_range(start: date, end: date) -> dict:
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        f = {
            "ga4": ex.submit(_safe, ga4_audience_metrics, start, end),
            "ga4_daily": ex.submit(_safe, ga4_daily_users_and_events, start, end),
            "stripe_m": ex.submit(_safe, stripe_metrics, start, end),
            "mrr_history": ex.submit(_safe, stripe_mrr_history, start, end),
            "bh": ex.submit(_safe, beehiiv_metrics, start, end),
            "bh_daily_rates": ex.submit(_safe, beehiiv_daily_rates, start, end),
            "new_subs_daily": ex.submit(_safe, beehiiv_daily_new_subscribers, start, end),
            "cog_sales": ex.submit(_safe, stripe_charges_daily_by_amounts, start, end, COG_AMOUNTS, False),
            "pdf_sales": ex.submit(_safe, stripe_charges_daily_by_amounts, start, end, PERSONALITY_AMOUNTS, True),
            "ads": ex.submit(_safe, google_ads_metrics, start, end),
            "modules_by_channel": ex.submit(_safe, ga4_modules_finished_by_channel, start, end),
            "modules_by_campaign": ex.submit(_safe, ga4_modules_finished_by_campaign, start, end),
            "kw_pos": ex.submit(_safe, gsc_keyword_position_daily, "personality test", start, end),
            "revenue_cat": ex.submit(_safe, stripe_revenue_by_category, start, end),
            "new_stripe_subs": ex.submit(_safe, stripe_new_subscribers_daily, start, end),
        }
        return {k: fut.result() for k, fut in f.items()}


def _scalar_or_default(v, default):
    """Unwrap _safe results: real values pass through, {"error": ...} becomes default."""
    if isinstance(v, dict) and "error" in v and len(v) == 1:
        return default
    return v


def main() -> None:
    today = date.today()
    print(f"[snapshot] {today.isoformat()} → starting...")

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        f_current_mrr = ex.submit(_safe, stripe_current_mrr)
        f_active_subs = ex.submit(_safe, stripe_active_subscriber_count)
        f_new_subs_monthly = ex.submit(_safe, stripe_new_subscribers_monthly)
        f_engaged = ex.submit(_safe, beehiiv_engaged_readers)
        f_revenue_ytd = ex.submit(_safe, revenue_year_to_date, today)
        f_avg_opens = ex.submit(_safe, beehiiv_avg_unique_opens_per_campaign)
        f_keyword_overall = ex.submit(_safe, gsc_keyword_position, "personality test")
        current_mrr = _scalar_or_default(f_current_mrr.result(), 0.0)
        active_subs = _scalar_or_default(f_active_subs.result(), 0)
        new_subs_monthly = _scalar_or_default(f_new_subs_monthly.result(), [])
        engaged = f_engaged.result()
        revenue_ytd = f_revenue_ytd.result()
        avg_unique_opens = f_avg_opens.result()
        keyword_overall = f_keyword_overall.result()

    periods = {}
    for label, days in PRESETS.items():
        start = today - timedelta(days=days - 1)
        end = today
        prior_end = start - timedelta(days=1)
        prior_start = prior_end - timedelta(days=days - 1)
        print(f"[snapshot] {label}: {start} → {end} (vs {prior_start} → {prior_end})")
        periods[label] = {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "prior_start": prior_start.isoformat(),
            "prior_end": prior_end.isoformat(),
            "days": days,
            "current": fetch_range(start, end),
            "prior": fetch_range(prior_start, prior_end),
        }

    # Daily-granular series for the whole selectable window (Jan 1, 2026 → today). The frontend
    # slices these to build any custom date range, so this bounds how far back Custom can reach.
    win_start = DAILY_WINDOW_FLOOR
    win_end = today
    print(f"[snapshot] daily window: {win_start} → {win_end}")
    win_kpi = fetch_range(win_start, win_end)  # full daily KPI series (ga4/stripe/mrr/beehiiv/ads/kw)
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        f_ch = ex.submit(_safe, ga4_modules_finished_by_channel_daily, win_start, win_end)
        f_cm = ex.submit(_safe, ga4_modules_finished_by_campaign_daily, win_start, win_end)
        f_rc = ex.submit(_safe, stripe_revenue_by_category_daily, win_start, win_end)
        f_or = ex.submit(_safe, stripe_other_revenue_daily, win_start, win_end)
        f_fp = ex.submit(_safe, ga4_funnel_by_page_daily, win_start, win_end)
        ch_res = f_ch.result()
        cm_res = f_cm.result()
        rc_res = f_rc.result()
        or_res = f_or.result()
        fp_res = f_fp.result()
    # Flow tab: exact per-preset blocks (one set of multi-range queries, 8 requests) and daily rows for
    # custom ranges (8 more). Each is a light date x first-user-channel report with the page rules as
    # filters (flow_model.py); a failure leaves the tab showing "awaiting the next refresh".
    preset_labels = list(PRESETS)
    flow_blocks = _safe(ga4_flow_ranges, [(date.fromisoformat(periods[k]["start"]), date.fromisoformat(periods[k]["end"]))
                                          for k in preset_labels])
    if isinstance(flow_blocks, list):
        for label, block in zip(preset_labels, flow_blocks):
            periods[label]["current"]["flow"] = block
    flow_daily = _safe(ga4_flow_daily, win_start, win_end)

    daily_window = {
        "start": win_start.isoformat(),
        "end": win_end.isoformat(),
        "kpi": win_kpi,
        "channel": ch_res if isinstance(ch_res, list) else [],
        "campaign": cm_res if isinstance(cm_res, list) else [],
        "revenue_category": rc_res if isinstance(rc_res, list) else [],
        # What the "Other" line is made of, per day and label. Left out when Stripe failed, so the
        # dashboard says the breakdown is missing instead of showing an empty one.
        **({"other_revenue": or_res} if isinstance(or_res, list) else {}),
        "funnel_by_page": fp_res if isinstance(fp_res, list) else [],
        "flow": flow_daily if isinstance(flow_daily, list) else [],
    }

    # Current beehiiv list size: a snapshot value (same across all windows). Used as the anchor
    # for the Total Subscribers curve, so custom ranges (which zero out per-window bh) still render.
    win_bh = win_kpi.get("bh") if isinstance(win_kpi.get("bh"), dict) else {}
    total_subscribers = int(win_bh.get("total_subscribers", 0) or 0)

    snapshot = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "today": today.isoformat(),
        "snapshots": {
            "current_mrr": current_mrr,
            "active_subscribers": active_subs,
            "total_subscribers": total_subscribers,
            "engaged_readers": engaged,
            "revenue_ytd": revenue_ytd,
            "avg_unique_opens_per_campaign": avg_unique_opens,
            "keyword_overall": keyword_overall,
            "new_subscribers_monthly_alltime": new_subs_monthly if isinstance(new_subs_monthly, list) else [],
        },
        "periods": periods,
        "daily_window": daily_window,
        "manual_revenue": manual_revenue_block(),
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(snapshot, default=str, indent=2))
    print(f"[snapshot] wrote {OUT} ({OUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
