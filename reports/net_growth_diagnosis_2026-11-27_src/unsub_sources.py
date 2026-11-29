"""Where the unsubscribes of the last 90 days were booked: One Helpful Idea, Clearer Thinking emails,
automation emails, or no email at all.

    .venv/bin/python reports/net_growth_diagnosis_2026-11-27_src/unsub_sources.py

Reads posts.json (fetch_posts.py), automations_all.json (every automation's per-email totals, pulled through
the beehiiv connector) and the Nov 27 walk; writes unsub_sources_90d.json and prints the table.

- The total is beehiiv's own daily "unsubscribed" series for the window (DAILY below, typed from the
  connector's get_subscriber_growth on 2026-11-29 and checked against its stated total).
- A newsletter send's unsubscribes are the ones beehiiv books on that post, whenever they happened, so a
  few clicks on older emails fall outside the window and a few on this window's emails are still to come.
- beehiiv reports an automation email's unsubscribes all-time only. analysis.automation_window turns
  that into an exact figure (email first sent inside the window, or last sent before it) or a range.
- "No email at all" = people who joined inside the window and are inactive with zero emails received
  (from the walk), so no email can have caused it. It is a floor: the walk only covers 2026 joiners.
"""
import importlib.util
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).parent
UTC = timezone.utc
spec = importlib.util.spec_from_file_location("net_growth_analysis_sources", HERE / "analysis.py")
az = importlib.util.module_from_spec(spec)
spec.loader.exec_module(az)

FIRST, LAST = date(2026, 8, 31), date(2026, 11, 28)
STATED_TOTAL = 50_376  # get_subscriber_growth totals.unsubscribed for FIRST..LAST, pulled 2026-11-29
DAILY = [
    421,  # Aug 31
    1346, 1254, 348, 924, 187, 182, 222, 188, 862, 466, 631, 545, 457, 611, 365, 334, 272, 252, 1387, 319, 559, 867, 258,
    613, 1028, 516, 315, 362, 1185, 1066,  # Sep
    293, 208, 144, 148, 228, 968, 237, 575, 382, 161, 143, 230, 187, 725, 189, 582, 252, 185, 237, 162, 1067, 1560, 4086,
    789, 407, 577, 397, 416, 649, 697, 212,  # Oct
    172, 235, 198, 159, 475, 1972, 463, 320, 328, 245, 568, 239, 182, 244, 282, 469, 1875, 966, 491, 1712, 281, 218, 258,
    192, 584, 189, 182, 1442,  # Nov 1-28
]


def ts(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=UTC).timestamp())


def automation_rows(automations: list, window_start: str) -> list:
    rows = []
    for a in automations:
        low = high = 0
        exact = True
        for e in a["emails"]:
            w = az.automation_window({
                "unsubscribes": e.get("unsubscribes"), "delivered": e.get("delivered"),
                "delivered_3m": (e.get("last_3_months") or {}).get("total_delivered"),
                "first_sent_at": e.get("first_sent_at"), "last_sent_at": e.get("last_sent_at")}, window_start)
            low, high, exact = low + w["low"], high + w["high"], exact and w["exact"]
        rows.append({"name": a["name"], "state": a["state"], "emails": len(a["emails"]),
                     "all_time_unsubscribes": sum(e.get("unsubscribes") or 0 for e in a["emails"]),
                     "window_low": low, "window_high": high, "exact": exact})
    return sorted(rows, key=lambda r: -r["window_high"])


def no_email_exits(walk_file: Path, start_ts: int) -> dict:
    """Subscribers who joined on or after start_ts and are inactive, by emails received (0, 1, more)."""
    out = {"joined": 0, "left": 0, "left_with_0_emails": 0, "left_with_1_email": 0}
    with walk_file.open() as f:
        for line in f:
            row = json.loads(line)
            if row["created"] < start_ts or row["status"] in ("invalid", "pending"):
                continue
            out["joined"] += 1
            if row["status"] == "inactive":
                received = (row.get("st") or [0, 0])[1] or 0
                out["left"] += 1
                out["left_with_0_emails"] += received == 0
                out["left_with_1_email"] += received == 1
    return out


def main():
    assert len(DAILY) == (LAST - FIRST).days + 1 and sum(DAILY) == STATED_TOTAL, (len(DAILY), sum(DAILY))
    posts = json.loads((HERE / "posts.json").read_text())["posts"]
    autos = json.loads((HERE / "automations_all.json").read_text())
    start, end = ts(FIRST), ts(LAST + timedelta(days=1))

    families = az.unsubscribes_by_family(posts, start, end)
    auto = automation_rows(autos["automations"], str(FIRST))
    auto_low, auto_high = sum(r["window_low"] for r in auto), sum(r["window_high"] for r in auto)
    walk = no_email_exits(HERE / "data" / "subscriptions_now.jsonl", start)
    on_sends = sum(f["unsubscribes"] for f in families.values())
    spam = sum(f["spam"] for f in families.values())

    # Independent recount of the send totals with a plain loop over the same window.
    recount = sum(p["unsubscribes"] for p in posts if start <= p["publish_ts"] < end)
    assert recount == on_sends, (recount, on_sends)

    worst = sorted((p for p in posts if start <= p["publish_ts"] < end and p["recipients"] >= az.MIN_SEND),
                   key=lambda p: -p["unsubscribes"] / p["recipients"])[:5]
    out = {
        "window": [str(FIRST), str(LAST)], "total_unsubscribed": STATED_TOTAL,
        "families": {k: {**v, "label": az.FAMILY_LABELS[k]} for k, v in families.items()},
        "booked_on_sends": on_sends, "spam_reports_on_sends": spam,
        "automations": auto, "automations_low": auto_low, "automations_high": auto_high,
        "automations_pulled_at": autos.get("pulled_at"),
        "not_booked_on_any_email": {"low": STATED_TOTAL - on_sends - auto_high, "high": STATED_TOTAL - on_sends - auto_low},
        "joined_in_window_per_walk": walk,
        "highest_rate_sends": [{"date": datetime.fromtimestamp(p["publish_ts"], tz=UTC).strftime("%Y-%m-%d"),
                                "subject": p["subject"], "family": az.send_family(p), "recipients": p["recipients"],
                                "unsubscribes": p["unsubscribes"],
                                "per_1000": round(1000 * p["unsubscribes"] / p["recipients"], 1)} for p in worst],
    }
    (HERE / "unsub_sources_90d.json").write_text(json.dumps(out, indent=1))

    def share(x):
        return f"{100 * x / STATED_TOTAL:.1f}%"

    print(f"Unsubscribes {FIRST} to {LAST}: {STATED_TOTAL:,}")
    for key, f in families.items():
        print(f"  {az.FAMILY_LABELS[key]:<62} {f['unsubscribes']:>7,} {share(f['unsubscribes']):>6}  "
              f"{f['sends']:>2} sends, {f['emails']:>10,} emails, {f['per_1000_emails']} per 1,000")
    print(f"  {'Automation emails':<62} {auto_low:>7,} to {auto_high:,} ({share(auto_low)} to {share(auto_high)})")
    for r in auto:
        if r["window_high"]:
            print(f"      {r['name']:<58} {r['window_low']:>6,} to {r['window_high']:,}"
                  f"{' (exact)' if r['exact'] else ''}  all-time {r['all_time_unsubscribes']:,}")
    rest = out["not_booked_on_any_email"]
    print(f"  {'Not booked on any email':<62} {rest['low']:>7,} to {rest['high']:,} ({share(rest['low'])} to {share(rest['high'])})")
    print(f"      of which joined in the window and left with 0 emails received: {walk['left_with_0_emails']:,} "
          f"(1 email: {walk['left_with_1_email']:,}; all exits of window joiners: {walk['left']:,} of {walk['joined']:,})")
    print(f"  spam reports on the window's sends: {spam}")
    print("  highest-rate sends:", [(w["date"], w["subject"][:40], w["unsubscribes"], w["per_1000"]) for w in out["highest_rate_sends"]])


if __name__ == "__main__":
    main()
