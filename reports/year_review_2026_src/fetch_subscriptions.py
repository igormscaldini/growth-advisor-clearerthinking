"""Walk every beehiiv subscription created in 2026, with each subscriber's engagement stats.

    .venv/bin/python reports/year_review_2026_src/fetch_subscriptions.py

Writes data/subscriptions_2026.jsonl next to this file (gitignored; no email addresses, see
beehiiv_walk.slim). One part per month is saved as it finishes, so an interrupted run resumes where
it stopped. Delete data/parts/ to start over. About 40 minutes for the whole year.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from beehiiv_walk import dedupe, walk_created_between  # noqa: E402

DATA = HERE / "data"
PARTS = DATA / "parts"
OUT = DATA / "subscriptions_2026.jsonl"
META = DATA / "walk_meta.json"
YEAR = 2026
SIX_HOURS = 6 * 3600


def month_bounds(year: int, month: int, now_ts: int):
    """(first second, last second) of a month in UTC, cut at now_ts; None when the month has not begun."""
    start = int(datetime(year, month, 1, tzinfo=timezone.utc).timestamp())
    nxt = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=timezone.utc)
    end = min(int(nxt.timestamp()) - 1, now_ts)
    return (start, end) if start <= now_ts else None


def main():
    PARTS.mkdir(parents=True, exist_ok=True)
    now_ts = int(datetime.now(timezone.utc).timestamp())
    for month in range(12, 0, -1):  # newest first: December is the month whose part can go stale
        part = PARTS / f"{YEAR}-{month:02d}.jsonl"
        bounds = month_bounds(YEAR, month, now_ts)
        if bounds is None or part.exists():
            continue
        rows = walk_created_between(bounds[0], bounds[1], segment_seconds=SIX_HOURS)
        tmp = part.with_suffix(".tmp")
        with tmp.open("w") as f:
            for row in rows:
                f.write(json.dumps(row, separators=(",", ":")) + "\n")
        tmp.rename(part)
        print(f"{YEAR}-{month:02d}: {len(rows)} records", flush=True)
    rows = []
    for part in sorted(PARTS.glob(f"{YEAR}-*.jsonl")):
        with part.open() as f:
            rows.extend(json.loads(line) for line in f)
    rows = dedupe(rows)
    with OUT.open("w") as f:
        for row in rows:
            f.write(json.dumps(row, separators=(",", ":")) + "\n")
    META.write_text(json.dumps({"walked_at": now_ts, "records": len(rows)}, indent=1))
    print(f"done: {len(rows)} records", flush=True)


if __name__ == "__main__":
    main()
