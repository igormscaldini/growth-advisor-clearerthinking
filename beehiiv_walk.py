"""Fast walk of the beehiiv subscriptions created in a time range, with custom fields and stats.

    from beehiiv_walk import walk_created_between
    rows = walk_created_between(start_ts, end_ts)

beehiiv list cursors are unpadded urlsafe base64 of {"value": "<ISO time>", "type": "time"} (verified
2026-11-27), so a `created desc` walk can start at any timestamp. The range is cut into segments and
several threads walk them behind ONE shared throttle (about 2.2 requests a second, the rate that ran
without a single 429 that day). 60k records take about five minutes instead of forty-five.

Rows are slimmed before they leave this module: no email address and no custom field that can hold a
name, address or free text. Shared by the Google Ads agent (ads_cohorts.py) and the net-growth report
(reports/net_growth_diagnosis_2026-11-27_src/fetch_subscriptions.py).
"""
from __future__ import annotations

import base64
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

NATIVE_FIELDS = ("id", "status", "created", "utm_source", "utm_medium", "utm_channel", "utm_campaign",
                 "referring_site", "subscription_tier")
STAT_FIELDS = ("total_sent", "total_received", "total_unique_opened", "total_unique_clicked")
# Custom fields that can hold a person's name, address or free text are never kept.
PII_HINTS = ("name", "email", "phone", "address")
THREADS = 10
THROTTLE_SECONDS = 0.45
DAY = 86400

_throttle_lock = threading.Lock()
_next_slot = [0.0]


def wait_for_slot(throttle: float = THROTTLE_SECONDS) -> None:
    """One shared queue for every thread: requests leave `throttle` seconds apart."""
    with _throttle_lock:
        now = time.monotonic()
        slot = max(now, _next_slot[0])
        _next_slot[0] = slot + throttle
    delay = slot - time.monotonic()
    if delay > 0:
        time.sleep(delay)


def forge_cursor(ts: int) -> str:
    """The cursor beehiiv would hand out for `ts` (records created before it come next)."""
    iso = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000000Z")
    raw = json.dumps({"value": iso, "type": "time"}, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def created_ts(sub: dict):
    ts = sub.get("created")
    if isinstance(ts, str):
        try:
            return int(datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp())
        except ValueError:
            return None
    return ts if isinstance(ts, int) else None


def slim(sub: dict) -> dict:
    """The fields an analysis needs, without the email or any personal custom field."""
    row = {k: sub.get(k) for k in NATIVE_FIELDS}
    row["created"] = created_ts(sub)
    stats = sub.get("stats") or {}
    row["st"] = [stats.get(k) or 0 for k in STAT_FIELDS]
    row["cf"] = {
        cf["name"]: cf["value"]
        for cf in sub.get("custom_fields") or []
        if cf.get("value") not in (None, "", False)
        and not any(h in (cf.get("name") or "").lower() for h in PII_HINTS)
    }
    return row


def day_segments(start_ts: int, end_ts: int, seconds: int = DAY) -> list:
    """(lower, upper) second bounds, inclusive on both ends, that tile [start_ts, end_ts] with no gap
    and no overlap."""
    if end_ts < start_ts:
        return []
    out, lower = [], start_ts
    while lower <= end_ts:
        upper = min(lower + seconds - 1, end_ts)
        out.append((lower, upper))
        lower = upper + 1
    return out


def walk_segment(lower: int, upper: int, url: str, headers: dict, get_page=None) -> list:
    """Every slimmed record created in [lower, upper], newest first."""
    if get_page is None:
        import data_layer as dl
        get_page = dl._beehiiv_get_page
    rows, cursor = [], forge_cursor(upper + 1)
    while True:
        wait_for_slot()
        r = get_page(url, headers=headers, timeout=(10, 90), params=[
            ("limit", 100), ("order_by", "created"), ("direction", "desc"),
            ("expand[]", "custom_fields"), ("expand[]", "stats"), ("cursor", cursor)])
        r.raise_for_status()
        body = r.json()
        subs = body.get("data") or []
        oldest = None
        for s in subs:
            ts = created_ts(s) or 0
            oldest = ts if oldest is None else min(oldest, ts)
            if lower <= ts <= upper:
                rows.append(slim(s))
        cursor = body.get("next_cursor") or ""
        if not subs or not body.get("has_more") or not cursor or oldest < lower:
            break
    return rows


def dedupe(rows: list) -> list:
    """First occurrence of each subscription id (segment edges can return a record twice)."""
    seen, out = set(), []
    for row in rows:
        if row["id"] in seen:
            continue
        seen.add(row["id"])
        out.append(row)
    return out


def walk_created_between(start_ts: int, end_ts: int, *, threads: int = THREADS, progress=None,
                         segment_seconds: int = DAY) -> list:
    """Every subscription record of the Clearer Thinking publication created in [start_ts, end_ts].
    Smaller segments spread a busy day over more threads (a viral day holds 10,000+ records) at the
    cost of one request per empty segment."""
    import data_layer as dl
    import local_ipv4

    local_ipv4.force_ipv4()   # this Mac's IPv6 route to beehiiv hangs for 10 s per request; harmless elsewhere

    api_key = os.environ["BEEHIIV_API_KEY"].strip()
    pub_id = os.environ["BEEHIIV_PUB_CLEARER_THINKING"].strip()
    headers = {"Authorization": f"Bearer {api_key}"}
    url = f"{dl.BEEHIIV_BASE}/publications/{pub_id}/subscriptions"
    segs = day_segments(start_ts, end_ts, segment_seconds)
    done = [0]

    def run(seg):
        rows = walk_segment(seg[0], seg[1], url, headers)
        done[0] += 1
        if progress:
            progress(done[0], len(segs))
        return rows

    with ThreadPoolExecutor(threads) as pool:
        parts = list(pool.map(run, segs))
    return dedupe([row for part in parts for row in part])
