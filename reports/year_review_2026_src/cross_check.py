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

"tools" (added 2027-01-01) recounts the table of sign-ups per tool, paid and organic:

8. Every record is read again with plain string handling, none of analysis.py's or the Nov 18
   report's functions, and each cell must equal datapoints.json. Beside it, the WIDE reading of paid
   (an ad at any visit, not only the first) shows how much the split depends on that rule.
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timedelta, timezone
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


# ---------- 8. sign-ups per tool ----------

EARLIER_WALK = HERE.parent / "net_growth_diagnosis_2026-11-27_src" / "data" / "subscriptions_now.jsonl"
AD_MEDIA = ("cpc", "paid_social")
EMPTY = ("", "(none)", "(not set)", "none")


def _at(*when) -> float:
    return datetime(*when, tzinfo=timezone.utc).timestamp()


UPLOADED_DECEMBER = _at(2026, 1, 1, 2)   # the upload of December 2025 sign-ups: not 2026 intake
TOOLS_WRITE = _at(2026, 3, 10)           # tools create the record themselves and write the older tools field
MEDIA_LIST = _at(2026, 3, 27, 15)        # ... each visit's medium
TOOLS_LIST = _at(2026, 3, 31, 10)        # ... the ordered list of tools


def plain_name(name: str) -> str:
    kept = "".join(ch if ch.isalnum() or ch == " " else " " if ch in "_-" else "" for ch in name.lower())
    words = kept.split()
    if words and words[0] == "the":
        words = words[1:]
    name = " ".join(words)
    return "charity effectiveness" if name == "can you guess which charities work" else name


def plain_reading(row: dict) -> tuple:
    """(tool or None, paid on the first visit, paid at any visit) for one record, or None when the
    record is not a 2026 sign-up."""
    if row.get("status") in FAILED:
        return None
    cf, made, channel = row.get("cf") or {}, row["created"], (row.get("utm_channel") or "").lower()
    if channel == "import" and made < UPLOADED_DECEMBER:
        return None
    listed = [t.strip().lower() for t in str(cf.get("Tools Tried (Pipe-Separated)") or "").split("|")]
    listed = [t for t in listed if t not in EMPTY]
    older = cf.get("Tools Tried (DEPRECATED)")
    older = [str(t).strip().lower() for t in (older if isinstance(older, list) else [older] if older else [])]
    older = [t for t in older if t not in EMPTY]
    visits = [m.strip().lower() for m in str(cf.get("UTM Media (Comma-Separated)") or "").split(",")]
    while visits and visits[0] == "":
        visits.pop(0)
    own_medium = (row.get("utm_medium") or "").strip().lower()
    tags = [t.strip().lower() for t in str(cf.get("MLA Tags (Comma-Separated)") or "").split(",") if t.strip()]

    ad_first = own_medium in AD_MEDIA or (made >= MEDIA_LIST and bool(visits) and visits[0] in AD_MEDIA)
    partner_page = bool(tags) and not listed and not older
    study = made >= TOOLS_LIST and (listed[0] == "who attracts you" if listed else bool(cf.get("Dating App Updates")))
    paid = ad_first or partner_page
    paid_wide = paid or own_medium in AD_MEDIA or any(m in AD_MEDIA for m in visits)

    batch = not (study or paid) and ((channel == "import" and bool(cf.get("Leaf"))) or channel == "recommendation")
    tool = None
    if batch:
        pass
    elif made >= TOOLS_LIST and listed:
        tool = listed[0]
    elif study:
        tool = "who attracts you"
    elif TOOLS_WRITE <= made < TOOLS_LIST and older:
        tool = older[0]
    elif partner_page:
        tool = tags[0].split("___")[-1]
    return (plain_name(tool) or None) if tool else None, paid, paid_wide


def tools() -> None:
    main = json.loads(MAIN.read_text())["subscribers"]["by_tool"]
    seen, table, wide = set(), defaultdict(Counter), Counter()
    for path in (WALK, EARLIER_WALK):      # the second file adds the records deleted from beehiiv since Nov 27
        with path.open() as handle:
            for line in handle:
                row = json.loads(line)
                if row["id"] in seen:
                    continue
                seen.add(row["id"])
                reading = plain_reading(row)
                if reading is None:
                    continue
                tool, paid, paid_wide = reading
                table[tool]["paid" if paid else "organic"] += 1
                wide[tool] += paid_wide
    named = {r["tool"]: r for r in main["tools"]}
    rest, wide_rest = Counter(), 0
    for tool, c in table.items():
        if tool is not None and tool not in named:
            rest.update(c)
            wide_rest += wide[tool]
    rows = [(r["label"], table[r["tool"]], r, wide[r["tool"]]) for r in main["tools"]]
    rows += [("Other tools", rest, main["others"], wide_rest), ("No tool on record", table[None], main["no_tool"], wide[None])]
    rows.append(("Total", sum(table.values(), Counter()), main["total"], sum(wide.values())))
    print(f"{'':32s}{'paid':>9}{'organic':>10}   {'main paid':>9}{'organic':>10}   {'paid, any visit':>16}")
    for label, mine, theirs, any_visit in rows:
        print(f"{label:32s}{mine['paid']:>9,}{mine['organic']:>10,}   {theirs['paid']:>9,}{theirs['organic']:>10,}   {any_visit:>16,}")
        assert (mine["paid"], mine["organic"]) == (theirs["paid"], theirs["organic"]), f"{label}: the recount differs"
        assert any_visit >= mine["paid"]
    assert len([t for t in table if t is not None and t not in named]) == main["others"]["tools"]
    ranked = sorted((t for t in table if t is not None), key=lambda t: (-sum(table[t].values()), t))
    assert ranked[:len(named)] == [r["tool"] for r in main["tools"]], "the recount ranks the tools differently"
    total = rows[-1]
    print(f"agrees on every cell and on the ranking. Paid on the sign-up visit: {total[1]['paid']:,} "
          f"({total[1]['paid'] / sum(total[1].values()):.1%}); counting an ad at any later visit too: {total[3]:,} "
          f"({total[3] / sum(total[1].values()):.1%}).")


CHECKS = {"subscribers": subscribers, "money": money, "tools": tools}

if __name__ == "__main__":
    for name in (sys.argv[1:] or list(CHECKS)):
        CHECKS[name]()
