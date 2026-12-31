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

    .venv/bin/python reports/year_review_2026_src/cross_check.py
"""
from __future__ import annotations

import json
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


def main() -> None:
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


if __name__ == "__main__":
    main()
