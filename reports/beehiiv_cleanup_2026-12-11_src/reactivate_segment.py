"""Set every member of a beehiiv segment back to Active (the undo of a bulk Unsubscribe).

    .venv/bin/python reports/beehiiv_cleanup_2026-12-11_src/reactivate_segment.py SEG_ID            # submit + wait
    .venv/bin/python reports/beehiiv_cleanup_2026-12-11_src/reactivate_segment.py SEG_ID --verify   # read every member's status

Route: `PUT /publications/{pub}/subscriptions` with `{"subscription_ids": [...], "new_status": "active"}`
(beehiiv's bulk status endpoint). It answers with a job id and works in the background; the job
(`GET /bulk_subscription_updates/{id}`) lists every id it skipped in `error_log`. Verified on a 3-record pilot
on 2026-12-13: status active within seconds, no welcome email, no automation enrolment.

Only run this on Igor's explicit yes for that segment: it changes subscriber records and adds to the plan's
subscriber count. Use a STATIC segment (a dynamic one that tests `status = 'inactive'` empties as the job runs).

Files (all under data/, which is gitignored: they hold subscription ids):
  data/reactivate_<seg>_ids.json     the member ids, pulled once, so a re-run works on the same people
  data/reactivate_<seg>_ledger.json  one entry per batch: job id, state, skipped ids with beehiiv's reason
A re-run skips batches already submitted and only waits for jobs that are not finished.
"""
import argparse
import json
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import fetch_overlap as fo  # noqa: E402  (loads .env, throttle, segment_ids)
from task_actions import _beehiiv_request  # noqa: E402  (retry on 429 / 5xx; a repeated PUT is harmless here)

BATCH = 1000
DONE_STATES = ("complete", "completed", "failed")


def chunks(ids, size):
    """Consecutive slices of `ids`, each at most `size` long."""
    return [ids[i:i + size] for i in range(0, len(ids), size)]


def pending_batches(n_batches, ledger):
    """Indexes of the batches that still have to be submitted (no job id in the ledger)."""
    sent = {b["index"] for b in ledger if b.get("job_id")}
    return [i for i in range(n_batches) if i not in sent]


def summarize(ledger, total):
    """Counts for the report: ids submitted, ids beehiiv skipped (by reason), jobs not finished."""
    submitted = sum(b["n"] for b in ledger if b.get("job_id"))
    reasons = Counter()
    for b in ledger:
        for e in b.get("error_log") or []:
            reasons[_reason(e)] += 1
    return {"total": total, "submitted": submitted, "skipped": sum(reasons.values()),
            "skipped_by_reason": dict(reasons),
            "jobs_open": sum(1 for b in ledger if b.get("job_id") and b.get("state") not in DONE_STATES),
            "jobs_failed": sum(1 for b in ledger if b.get("state") == "failed")}


def _reason(entry):
    if isinstance(entry, dict):
        return str(entry.get("reason") or entry.get("error") or entry.get("message") or "unknown")
    return str(entry).split(":", 1)[-1].strip() or "unknown"


def _paths(seg_id):
    data = HERE / "data"
    data.mkdir(exist_ok=True)
    key = seg_id.replace("seg_", "")[:8]
    return data / f"reactivate_{key}_ids.json", data / f"reactivate_{key}_ledger.json"


def _load_ids(seg_id, ids_path):
    if ids_path.exists():
        return json.loads(ids_path.read_text())
    ids = sorted(fo.segment_ids(seg_id))
    ids_path.write_text(json.dumps(ids))
    return ids


def _call(method, url, **kwargs):
    fo.throttle()
    return _beehiiv_request(method, url, {**fo.HEADERS, "Content-Type": "application/json"}, **kwargs)


def submit(ids, ledger, ledger_path, batch=BATCH):
    parts = chunks(ids, batch)
    for i in pending_batches(len(parts), ledger):
        r = _call("PUT", f"{fo.BASE}/subscriptions", json={"subscription_ids": parts[i], "new_status": "active"})
        if r.status_code != 200:
            print(f"batch {i}: HTTP {r.status_code} {r.text[:300]} -- stopping, nothing else sent", flush=True)
            return False
        ledger.append({"index": i, "n": len(parts[i]), "job_id": r.json()["data"]["subscription_update_id"],
                       "state": "submitted", "submitted_at": int(time.time())})
        ledger_path.write_text(json.dumps(ledger))
        print(f"batch {i + 1}/{len(parts)} submitted ({len(parts[i])} ids)", flush=True)
    return True


def wait(ledger, ledger_path, timeout_s=3600):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        open_jobs = [b for b in ledger if b.get("job_id") and b.get("state") not in DONE_STATES]
        if not open_jobs:
            return True
        for b in open_jobs:
            r = _call("GET", f"{fo.BASE}/bulk_subscription_updates/{b['job_id']}")
            if r.status_code != 200:
                continue
            d = r.json()
            d = d.get("data", d)
            b["state"] = d.get("status") or b["state"]
            if b["state"] in DONE_STATES:
                b["error_log"] = d.get("error_log") or []
                b["failure_reason"] = d.get("failure_reason") or ""
        ledger_path.write_text(json.dumps(ledger))
        left = sum(1 for b in ledger if b.get("state") not in DONE_STATES)
        print(f"{len(ledger) - left}/{len(ledger)} jobs finished", flush=True)
        if left:
            time.sleep(10)
    return False


def verify(seg_id):
    """Status of every member, read back from beehiiv (full records stay in memory, only counts are printed)."""
    url = f"{fo.BASE}/segments/{seg_id}/members"
    first = fo.get(url, [("limit", 100), ("page", 1)]).json()

    def page(n):
        r = fo.get(url, [("limit", 100), ("page", n)])
        r.raise_for_status()
        return [(m["id"], m.get("status")) for m in r.json()["data"]]

    seen = {m["id"]: m.get("status") for m in first["data"]}
    with ThreadPoolExecutor(fo.THREADS) as pool:
        for rows in pool.map(page, range(2, first["total_pages"] + 1)):
            seen.update(rows)
    return {"members_read": len(seen), "segment_says": first["total_results"], "by_status": dict(Counter(seen.values()))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("segment_id")
    ap.add_argument("--verify", action="store_true", help="only read every member's status, change nothing")
    args = ap.parse_args()
    fo.connect()
    if args.verify:
        print(json.dumps(verify(args.segment_id)))
        return
    ids_path, ledger_path = _paths(args.segment_id)
    ids = _load_ids(args.segment_id, ids_path)
    ledger = json.loads(ledger_path.read_text()) if ledger_path.exists() else []
    print(f"{len(ids)} members, {len(pending_batches(len(chunks(ids, BATCH)), ledger))} batches to submit", flush=True)
    ok = submit(ids, ledger, ledger_path)
    finished = wait(ledger, ledger_path)
    print(json.dumps(dict(summarize(ledger, len(ids)), all_submitted=ok, all_finished=finished)))


if __name__ == "__main__":
    main()
