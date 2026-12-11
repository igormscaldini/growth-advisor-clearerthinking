"""Independent recount of the beehiiv cleanup candidates from the local walk (data/active.jsonl).

    .venv/bin/python reports/beehiiv_cleanup_2026-12-11_src/analysis.py

beehiiv's segment engine sizes the candidate groups (segments.json, typed in from the connector).
This file recounts what the API's lifetime stats allow, from the raw records, and adds the two
things beehiiv cannot see: who paid CT through Stripe, and who shows signs of life outside email
(came back to a tool, bought something, joined a workshop or challenge). Writes datapoints.json.

API stats are lifetime only (no "last opened" date) and do not show suppression, so the local
recount checks the NEVER-engaged groups; recency and suppression come from beehiiv's segments.
"""
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
DAY = 86400

# Custom fields whose presence means the person did something with CT besides receiving email.
SIGN_OF_LIFE_FIELDS = (
    "Cognitive Assessment Purchase", "Personality Test PDF Purchase", "Supporter Tier",
    "Clearer Thinking Plus Tier", "Beta Testers", "7-Day Decision Making Challenge",
    "7-Day Critical Thinking Challenge", "Form New Habits Workshop", "Meditation",
)
# Fields that tie the record to a partner deal: not a reason to keep, but to check before removing.
PARTNER_FIELDS = ("MLA Tags (Comma-Separated)", "Leaf", "BlueDot Subs")
TOOLS_FIELD = "Tools Tried (Pipe-Separated)"


def stats(row):
    """(received, unique opened, unique clicked) from the walk's st = [sent, received, opened, clicked]."""
    _sent, received, opened, clicked = row["st"]
    return received, opened, clicked


def never_engaged(row) -> bool:
    _, opened, clicked = stats(row)
    return opened == 0 and clicked == 0


def age_days(row, now_ts: int) -> float:
    return (now_ts - (row.get("created") or now_ts)) / DAY


def tool_visits(row) -> int:
    """Non-empty entries in the pipe-separated tools list (first = the sign-up visit)."""
    value = (row.get("cf") or {}).get(TOOLS_FIELD) or ""
    return sum(1 for part in str(value).split("|") if part.strip())


def sign_of_life(row) -> bool:
    """Evidence the person is alive for CT outside email: paid, a return tool visit, or an event flag."""
    cf = row.get("cf") or {}
    return bool(row.get("stripe")) or tool_visits(row) >= 2 or any(cf.get(k) for k in SIGN_OF_LIFE_FIELDS)


def partner_tied(row) -> bool:
    cf = row.get("cf") or {}
    return any(cf.get(k) for k in PARTNER_FIELDS)


def bucket(row, now_ts: int) -> str:
    """Local equivalent of the report's tiers, using the record's created date (not signup_date).

    t2_like   never opened or clicked, on the list 365+ days, 20+ emails received
    t2_young  same but on the list under 365 days (import records can carry an old signup_date)
    w2_like   never engaged, 60-180 days, 15+ received
    other     everyone else
    """
    received, _, _ = stats(row)
    if not never_engaged(row):
        return "other"
    age = age_days(row, now_ts)
    if received >= 20 and age >= 365:
        return "t2_like"
    if received >= 20:
        return "t2_young"
    if 60 <= age < 180 and received >= 15:
        return "w2_like"
    return "other"


def summarize(rows, now_ts: int) -> dict:
    out = {"rows": 0, "buckets": Counter(), "never_engaged": 0, "never_engaged_365d": 0,
           "never_engaged_180d_20plus": 0, "by_bucket": {}}
    detail = {}
    for row in rows:
        out["rows"] += 1
        b = bucket(row, now_ts)
        out["buckets"][b] += 1
        if never_engaged(row):
            out["never_engaged"] += 1
            age = age_days(row, now_ts)
            out["never_engaged_365d"] += age >= 365
            out["never_engaged_180d_20plus"] += age >= 180 and stats(row)[0] >= 20
        d = detail.setdefault(b, Counter())
        d["n"] += 1
        d["stripe"] += bool(row.get("stripe"))
        d["sign_of_life"] += sign_of_life(row)
        d["tool_return_visit"] += tool_visits(row) >= 2
        d["partner_tied"] += partner_tied(row)
        d[f"channel:{row.get('utm_channel') or '(none)'}"] += 1
        d[f"year_created:{datetime.fromtimestamp(row.get('created') or 0, tz=timezone.utc).year}"] += 1
        received = stats(row)[0]
        band = "0-19" if received < 20 else "20-39" if received < 40 else "40-79" if received < 80 else "80+"
        d[f"received:{band}"] += 1
    out["buckets"] = dict(out["buckets"])
    out["by_bucket"] = {k: dict(v) for k, v in detail.items()}
    return out


def load(path):
    with open(path) as f:
        for line in f:
            yield json.loads(line)


def main():
    meta = json.loads((HERE / "data" / "walk_meta.json").read_text())
    result = summarize(load(HERE / "data" / "active.jsonl"), meta["as_of_ts"])
    result["as_of_utc"] = datetime.fromtimestamp(meta["as_of_ts"], tz=timezone.utc).strftime("%Y-%m-%d %H:%M")
    result["stripe_addresses_hashed"] = meta.get("stripe_addresses")
    (HERE / "datapoints.json").write_text(json.dumps(result, indent=2, sort_keys=True))
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
