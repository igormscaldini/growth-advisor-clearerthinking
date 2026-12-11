"""Walk every ACTIVE subscription of the Clearer Thinking publication, with lifetime stats.

    .venv/bin/python reports/beehiiv_cleanup_2026-12-11_src/fetch_active.py

Writes data/active.jsonl (gitignored, no emails) next to this file: one row per active
subscription with its native fields, lifetime stats [sent, received, unique opened, unique
clicked], the non-personal custom fields, and `stripe` = whether the address belongs to anyone
who ever paid CT through Stripe (customers + paid Checkout Sessions). The email itself is only
compared in memory against a set of SHA-256 hashes and never written.

This is the independent cross-check of the beehiiv segment counts used in the cleanup report,
and the only way to see Stripe buyers among the cleanup candidates (beehiiv does not know who
paid through Stripe).

The cursor forging and the shared throttle come from the Nov 27 net-growth walk (one source).
Windows are one calendar day each (UTC), walked by ten threads behind one throttle; each
finished window is saved in data/parts/, so an interrupted run resumes. Delete data/ to restart.
"""
import hashlib
import importlib.util
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

import data_layer as dl  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "netgrowth_walk", ROOT / "reports" / "net_growth_diagnosis_2026-11-27_src" / "fetch_subscriptions.py")
_walk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_walk)
forge_cursor, wait_for_slot, slim = _walk.forge_cursor, _walk.wait_for_slot, _walk.slim

DATA = HERE / "data"
PARTS = DATA / "parts"
OUT = DATA / "active.jsonl"
META = DATA / "walk_meta.json"
FLOOR_TS = int(datetime(2025, 4, 1, tzinfo=timezone.utc).timestamp())  # publication created 2025-04-09
DAY = 86400
THREADS = 10


def email_hash(email: str) -> str:
    return hashlib.sha256((email or "").strip().lower().encode()).hexdigest()


def stripe_hashes() -> set:
    """Hashes of every address that is a Stripe customer or completed a paid Checkout Session."""
    import stripe
    stripe.api_key = os.environ["STRIPE_SECRET_KEY"].strip()
    hashes = set()
    for c in stripe.Customer.list(limit=100).auto_paging_iter():
        c = c.to_dict()
        if c.get("email"):
            hashes.add(email_hash(c["email"]))
    for s in stripe.checkout.Session.list(limit=100, status="complete").auto_paging_iter():
        s = s.to_dict()
        if s.get("payment_status") in ("paid", "no_payment_required"):
            details = s.get("customer_details") or {}
            if details.get("email"):
                hashes.add(email_hash(details["email"]))
    return hashes


def windows(now_ts: int) -> list:
    cuts = list(range(FLOOR_TS, now_ts, DAY)) + [now_ts]
    return [(cuts[i], cuts[i + 1] - 1) for i in range(len(cuts) - 1)]


def walk_window(index, lower, upper, url, headers, paid) -> int:
    part = PARTS / f"w_{index:04d}.jsonl"
    if part.exists():
        return sum(1 for _ in part.open())
    rows, cursor = [], forge_cursor(upper + 1)
    while True:
        wait_for_slot()
        r = dl._beehiiv_get_page(url, headers=headers, timeout=(10, 90), params=[
            ("limit", 100), ("order_by", "created"), ("direction", "desc"), ("status", "active"),
            ("expand[]", "custom_fields"), ("expand[]", "stats"), ("cursor", cursor)])
        r.raise_for_status()
        body = r.json()
        subs = body.get("data") or []
        oldest = None
        for s in subs:
            ts = dl._sub_created_ts(s) or 0
            oldest = ts if oldest is None else min(oldest, ts)
            if lower <= ts <= upper:
                row = slim(s)
                row["stripe"] = email_hash(s.get("email")) in paid
                rows.append(row)
        cursor = body.get("next_cursor") or ""
        if not subs or not body.get("has_more") or not cursor or oldest < lower:
            break
    tmp = part.with_suffix(".tmp")
    with tmp.open("w") as f:
        for row in rows:
            f.write(json.dumps(row, separators=(",", ":")) + "\n")
    tmp.rename(part)
    return len(rows)


def main():
    api_key = os.environ["BEEHIIV_API_KEY"].strip()
    pub_id = os.environ["BEEHIIV_PUB_CLEARER_THINKING"].strip()
    headers = {"Authorization": f"Bearer {api_key}"}
    url = f"{dl.BEEHIIV_BASE}/publications/{pub_id}/subscriptions"

    PARTS.mkdir(parents=True, exist_ok=True)
    meta = json.loads(META.read_text()) if META.exists() else {"as_of_ts": int(time.time())}
    META.write_text(json.dumps(meta))
    paid = stripe_hashes()
    print(f"{len(paid)} Stripe buyer addresses hashed", flush=True)
    segs = windows(meta["as_of_ts"])
    done, started = [0], time.time()

    def run(job):
        index, (lower, upper) = job
        n = walk_window(index, lower, upper, url, headers, paid)
        done[0] += 1
        if done[0] % 25 == 0 or done[0] == len(segs):
            print(f"{done[0]}/{len(segs)} days, {time.time() - started:.0f}s", flush=True)
        return n

    with ThreadPoolExecutor(THREADS) as pool:
        counts = list(pool.map(run, enumerate(segs)))

    seen, kept = set(), 0
    with OUT.open("w") as out:
        for index in range(len(segs)):
            with (PARTS / f"w_{index:04d}.jsonl").open() as f:
                for line in f:
                    sub_id = json.loads(line)["id"]
                    if sub_id not in seen:
                        seen.add(sub_id)
                        out.write(line)
                        kept += 1
    meta.update({"rows_with_edge_duplicates": sum(counts), "rows": kept, "stripe_addresses": len(paid),
                 "done": True})
    META.write_text(json.dumps(meta))
    print(f"done: {kept} unique active rows -> {OUT}")


if __name__ == "__main__":
    main()
