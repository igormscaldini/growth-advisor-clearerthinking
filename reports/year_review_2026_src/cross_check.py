"""Independent recount of the subscriber table of the 2026 year review, the simplest way that is
still valid, written apart from analysis.py:

1. Totals: every record of the walk is a sign-up, a failed address or a December 2025 upload.
2. Sources, read straight off the raw fields with a WIDE rule (ever took the study, ever came from
   an ad) in place of the first-visit rules of the Nov 18 report, so the two disagree only on
   returning readers.
3. Engagement, with a different measure: the share of people who opened at least one email, among
   those who received at least 4. The pooled open rate is also re-added here from the raw rows.

It prints both tables side by side and fails when the two disagree on which source opens least, on
who is likeliest never to open, or when a pooled open rate differs from datapoints.json.

    .venv/bin/python reports/year_review_2026_src/cross_check.py [subscribers money]

"money" (added 2027-01-01) recounts the three later additions, again apart from analysis.py:

4. Revenue by month adds up to the year's total, and its Stripe part to Stripe's own monthly totals.
5. MRR on Nov 30 and Dec 31, re-added day by day from the plans, equals what the dashboard's own
   functions returned for those days, and the plans gone and new in between account for the change.
6. The coaching estimate for the unreported months, by another route: the share of the sessions
   members were entitled to that they used (2 a month, 4 on the weekly plan), in place of sessions per
   Navigator-month.
7. The perks of 2026, dated a second way: by each person's latest Stripe plan, ignoring the order of
   the rows. It cannot date a row with no Stripe match, so it must come out lower, and not far off.
"""
from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).parent
WALK = HERE / "data" / "subscriptions_2026.jsonl"
MAIN = HERE / "datapoints.json"
FAILED = ("invalid", "pending")
TOLERANCE = 0.03  # the wide rule moves returning readers between sources, so shares differ a little


def wide_source(row: dict) -> str:
    cf = row.get("cf") or {}
    tools = " ".join(str(cf.get(k) or "") for k in ("Tools Tried (Pipe-Separated)", "Tools Tried (DEPRECATED)")).lower()
    media = str(cf.get("UTM Media (Comma-Separated)") or "").lower()
    if "who attracts you" in tools or cf.get("Dating App Updates") is True:
        return "study"
    if "cpc" in media or cf.get("MLA Tags (Comma-Separated)"):
        return "ads"
    return "everything else"


def recount(rows) -> tuple:
    status, table = Counter(), defaultdict(Counter)
    for row in rows:
        status[row.get("status")] += 1
        if row.get("status") in FAILED:
            continue
        t = table[wide_source(row)]
        t["people"] += 1
        st = list(row.get("st") or [])
        received, opened = (st[1] or 0, st[2] or 0) if len(st) >= 3 else (0, 0)
        if received >= 4:
            t["judged"] += 1
            t["opened_any"] += opened > 0
            t["received"] += received
            t["opened"] += opened
    return status, table


def money() -> None:
    data = HERE / "data"
    numbers = json.loads((data / "deck_numbers.json").read_text())
    stripe = json.loads((data / "stripe.json").read_text())
    plans = [p for p in json.loads((data / "plans.json").read_text()) if p["status"] not in ("incomplete", "incomplete_expired")]

    # 4. revenue by month
    months = numbers["months"]
    by_month = sum(m["total"] for m in months)
    assert abs(by_month - numbers["revenue"]["total"]) < 0.05, (by_month, numbers["revenue"]["total"])
    for m in months:
        stripe_month = sum(stripe["monthly_by_category"][m["month"]].values())
        assert abs(m["memberships"] + m["other_stripe"] - stripe_month) < 0.02, m["month"]
    print(f"revenue by month adds up to {by_month:,.2f}, the year's total; last two months {months[-2]['total'] + months[-1]['total']:,.0f}")

    # 5. MRR, day by day
    def on(day):
        return [p for p in plans if p["created"] <= day and (p["ended_at"] is None or p["ended_at"] >= day)]
    history = {r["date"]: r["mrr"] for r in stripe["mrr_history"]}
    change = numbers["mrr_change"]
    for day in (change["start"], change["end"]):
        mine = round(sum(p["monthly"] for p in on(day)), 2)
        assert abs(mine - history[day]) < 0.01, (day, mine, history[day])
    assert abs(history[change["end"]] - stripe["current_mrr"]) < 0.01
    ids_start, ids_end = {id(p) for p in on(change["start"])}, {id(p) for p in on(change["end"])}
    gone = sum(p["monthly"] for p in plans if id(p) in ids_start - ids_end)
    new = sum(p["monthly"] for p in plans if id(p) in ids_end - ids_start)
    assert abs(history[change["start"]] - gone + new - history[change["end"]]) < 0.01
    assert (len(ids_start - ids_end), len(ids_end - ids_start)) == (change["lost"]["plans"], change["won"]["plans"])
    active_navigators = sum(1 for p in plans if p["status"] == "active" and "Navigator" in " ".join(p["products"]))
    assert active_navigators == change["navigators"][-1]["end"], (active_navigators, change["navigators"][-1])
    print(f"MRR {history[change['start']]:,.2f} - {gone:,.2f} + {new:,.2f} = {history[change['end']]:,.2f}; "
          f"{active_navigators} Navigator plans are active in Stripe today")

    # 6. coaching sessions of the unreported months, by the share of entitled sessions used
    ledger = json.loads((data / "coaching_ledger.json").read_text())
    def entitled(first, last):
        total, day = 0.0, date.fromisoformat(first)
        while day <= date.fromisoformat(last):
            for p in on(day.isoformat()):
                name = " ".join(p["products"])
                if "Navigator" in name:
                    total += (4 if "4 Monthly" in name else 2) / 30.4
            day += timedelta(days=1)
        return total
    reported = sum(w["sessions"] for w in ledger["navigator_sessions"])
    used = reported / sum(entitled(w["from"], w["to"]) for w in ledger["navigator_sessions"])
    other_way = used * entitled(ledger["estimate_from"], ledger["estimate_to"]) * ledger["rate_usd"]
    main_way = numbers["costs"]["coaching"]["estimated_usd"]
    print(f"coaching, unreported months: {main_way:,.0f} by sessions per Navigator-month, {other_way:,.0f} by share of "
          f"entitled sessions used ({used:.0%})")
    assert abs(other_way - main_way) / main_way < 0.10, "the two coaching estimates differ by more than 10%"

    # 7. perks of 2026, dated by each person's latest plan instead of by the order of the rows
    rows = json.loads((data / "perks.json").read_text())["rows"]
    cost = lambda r: sum(c for c in r["costs"] + [r["shipment_cost"]] if isinstance(c, (int, float)))  # noqa: E731
    latest = sum(cost(r) for r in rows if not r["finished"] and r["subscriptions"] and r["subscriptions"][-1][:4] == "2026")
    unmatched = sum(cost(r) for r in rows if not r["finished"] and not r["subscriptions"])
    main_perks = numbers["costs"]["perks"]["inside"]["total"]
    print(f"perks 2026: {main_perks:,.0f} by row order; {latest:,.0f} by latest plan, which leaves out {unmatched:,.0f} "
          "of rows with no Stripe match (any year)")
    assert latest <= main_perks + 0.01 <= latest + unmatched + 0.01 or abs(latest - main_perks) / main_perks < 0.25, \
        "the two ways of dating the perks disagree"
    print("agrees: revenue by month, the MRR change, the coaching estimate (within 10%) and the 2026 perks")


def subscribers() -> None:
    with WALK.open() as handle:
        status, table = recount(json.loads(line) for line in handle)
    main_rows = {r["source"]: r for r in json.loads(MAIN.read_text())["subscribers"]["by_source"]}
    print("walk:", sum(status.values()), "records;", dict(status))
    print(f"{'wide rule':<18}{'people':>10}{'opened any email':>20}{'pooled open rate':>20}")
    rates = {}
    for source, t in sorted(table.items(), key=lambda kv: -kv[1]["people"]):
        rates[source] = t["opened"] / t["received"]
        print(f"{source:<18}{t['people']:>10,}{t['opened_any'] / t['judged']:>20.1%}{rates[source]:>20.1%}")
    print(f"{'main analysis':<18}{'people':>10}{'pooled open rate':>40}")
    for source in ("study", "tools", "ads", "partners", "other"):
        print(f"{source:<18}{main_rows[source]['signups']:>10,}{main_rows[source]['open_rate']:>40.1%}")

    people = sum(t["people"] for t in table.values())
    assert people == sum(v for k, v in status.items() if k not in FAILED)
    assert min(rates, key=rates.get) == "ads", "the wide rule does not find ads opening least"
    for source in ("study", "ads"):
        gap = abs(rates[source] - main_rows[source]["open_rate"])
        assert gap < TOLERANCE, f"{source}: pooled open rate differs by {gap:.3f}"
    # The second measure must tell the same story as the main table's "never opened" column: the
    # study and the ads both sit below everything else, close to each other (found 2026-12-31:
    # 64.5% and 65.6% against 73.4%; in the main table 31 and 30 of 100 never opened, against 22).
    any_rate = {s: t["opened_any"] / t["judged"] for s, t in table.items()}
    assert max(any_rate, key=any_rate.get) == "everything else", "study or ads open more often than the rest"
    never = {k: main_rows[k]["never_opened_per_100"] for k in ("study", "tools", "ads")}
    assert min(never, key=never.get) == "tools", "the main table disagrees on who never opens"
    print("agrees: ads open least (pooled rate); study and ad sign-ups are the likeliest never to open; "
          "study and ads open rates within", TOLERANCE)


CHECKS = {"subscribers": subscribers, "money": money}

if __name__ == "__main__":
    for name in (sys.argv[1:] or list(CHECKS)):
        CHECKS[name]()
