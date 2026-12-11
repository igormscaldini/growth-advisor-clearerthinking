"""Which cleanup candidates paid CT through Stripe? (Fast path: no full-list walk.)

    .venv/bin/python reports/beehiiv_cleanup_2026-12-11_src/fetch_overlap.py SEG_ID [SEG_ID ...]

1. Pulls the member subscription ids of each given beehiiv segment (`/segments/{id}/results`,
   page-numbered, so pages are fetched in parallel).
2. Looks up every Stripe buyer address (customers + paid Checkout Sessions + the customers of current subscriptions) in beehiiv by email (`/subscriptions/by_email/...`); emails stay in memory and are never written.
3. Writes data/overlap.json: per segment, its size, how many members are Stripe buyers and how many of those pay for a subscription today (active, past_due or trialing), plus the lifetime stats of those buyers (no emails, no ids).
"""
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

import data_layer as dl  # noqa: E402

THREADS = 8
INTERVAL = 0.25  # one request every 0.25 s across all threads; _beehiiv_get backs off on 429
_lock, _next = threading.Lock(), [0.0]


def throttle():
    with _lock:
        slot = max(time.monotonic(), _next[0])
        _next[0] = slot + INTERVAL
    time.sleep(max(0.0, slot - time.monotonic()))


def get(url, params=None):
    throttle()
    r = dl._beehiiv_get_page(url, headers=HEADERS, params=params or [], timeout=(10, 60))
    return r


CURRENT_STATUSES = ("active", "past_due", "trialing")


def stripe_emails():
    """(every buyer address, the addresses paying for a subscription today), lower-cased."""
    import stripe
    stripe.api_key = os.environ["STRIPE_SECRET_KEY"].strip()
    emails, current = set(), set()
    for status in CURRENT_STATUSES:
        for sub in stripe.Subscription.list(limit=100, status=status, expand=["data.customer"]).auto_paging_iter():
            cust = sub.to_dict().get("customer") or {}
            e = (cust.get("email") or "").strip().lower() if isinstance(cust, dict) else ""
            if e:
                current.add(e)
    for c in stripe.Customer.list(limit=100).auto_paging_iter():
        e = (c.to_dict().get("email") or "").strip().lower()
        if e:
            emails.add(e)
    for s in stripe.checkout.Session.list(limit=100, status="complete").auto_paging_iter():
        s = s.to_dict()
        if s.get("payment_status") in ("paid", "no_payment_required"):
            e = ((s.get("customer_details") or {}).get("email") or "").strip().lower()
            if e:
                emails.add(e)
    return emails | current, current


def segment_ids(seg_id: str) -> set:
    url = f"{BASE}/segments/{seg_id}/results"
    first = get(url, [("limit", 100), ("page", 1)]).json()
    pages = first["total_pages"]
    ids = set(first["data"])

    def page(n):
        r = get(url, [("limit", 100), ("page", n)])
        r.raise_for_status()
        return r.json()["data"]

    with ThreadPoolExecutor(THREADS) as pool:
        for chunk in pool.map(page, range(2, pages + 1)):
            ids.update(chunk)
    if len(ids) != first["total_results"]:  # membership moved while paging (dynamic segment): report, do not hide
        print(f"WARNING {seg_id}: fetched {len(ids)} ids, beehiiv says {first['total_results']}", flush=True)
    return ids


def lookup(email: str):
    r = get(f"{BASE}/subscriptions/by_email/{quote(email, safe='')}", [("expand[]", "stats")])
    if r.status_code == 404:
        return None
    r.raise_for_status()
    d = r.json()["data"]
    st = d.get("stats") or {}
    return {"id": d["id"], "status": d.get("status"), "received": st.get("total_received") or 0,
            "opened": st.get("total_unique_opened") or 0, "clicked": st.get("total_unique_clicked") or 0}


def connect():
    """Point the helpers above at the Clearer Thinking publication (also used by check_union.py)."""
    global HEADERS, BASE
    HEADERS = {"Authorization": f"Bearer {os.environ['BEEHIIV_API_KEY'].strip()}"}
    BASE = f"{dl.BEEHIIV_BASE}/publications/{os.environ['BEEHIIV_PUB_CLEARER_THINKING'].strip()}"


def main(seg_args):
    connect()
    started = time.time()
    emails, current = stripe_emails()
    print(f"{len(emails)} Stripe buyer addresses, {len(current)} paying today ({time.time() - started:.0f}s)", flush=True)
    ordered = sorted(emails)
    with ThreadPoolExecutor(THREADS) as pool:
        found = list(pool.map(lookup, ordered))
    buyers = [dict(b, current=e in current) for e, b in zip(ordered, found) if b]
    del emails, ordered, found
    active_buyers = [b for b in buyers if b["status"] == "active"]
    print(f"{len(buyers)} found in beehiiv, {len(active_buyers)} active ({time.time() - started:.0f}s)", flush=True)
    buyer_ids = {b["id"]: b for b in active_buyers}
    out = {"stripe_buyers_in_beehiiv": len(buyers), "stripe_buyers_active": len(active_buyers),
           "current_paying": len(current), "current_paying_in_beehiiv": sum(1 for b in buyers if b["current"]),
           "current_paying_by_beehiiv_status": {}, "segments": {}}
    for b in buyers:
        if b["current"]:
            k = b["status"] or "unknown"
            out["current_paying_by_beehiiv_status"][k] = out["current_paying_by_beehiiv_status"].get(k, 0) + 1
    for seg in seg_args:
        ids = segment_ids(seg)
        hit = [buyer_ids[i] for i in ids if i in buyer_ids]
        out["segments"][seg] = {
            "members": len(ids), "stripe_buyers": len(hit),
            "current_paying": sum(1 for b in hit if b["current"]),
            "stripe_buyers_never_opened": sum(1 for b in hit if b["opened"] == 0 and b["clicked"] == 0),
            "stripe_buyers_received": sorted(b["received"] for b in hit),
        }
        print(f"{seg}: {len(ids)} members, {len(hit)} Stripe buyers ({time.time() - started:.0f}s)", flush=True)
        (HERE / "data").mkdir(exist_ok=True)
        (HERE / "data" / "overlap.json").write_text(json.dumps(out, indent=2))  # after every segment: a late failure keeps the rest
    print(json.dumps({k: v for k, v in out.items() if k != "segments"}))


if __name__ == "__main__":
    main(sys.argv[1:])
