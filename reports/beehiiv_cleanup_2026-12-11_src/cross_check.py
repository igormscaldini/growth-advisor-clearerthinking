"""Compare beehiiv's segment counts (segments.json) with the local recount (datapoints.json).

    .venv/bin/python reports/beehiiv_cleanup_2026-12-11_src/cross_check.py

The two use different clocks and definitions, so they should agree closely, not exactly:
beehiiv filters on signup_date and "delivered" (unique_sends); the walk on the record's created
date and total_received. Writes cross_check_results.json.
"""
import json
from pathlib import Path

HERE = Path(__file__).parent


def pct_diff(a, b):
    return round(100 * (a - b) / b, 2) if b else None


def main():
    seg = json.loads((HERE / "segments.json").read_text())
    dp = json.loads((HERE / "datapoints.json").read_text())
    pairs = [
        ("active subscribers", seg["P0"]["n"], dp["rows"]),
        ("never opened or clicked, 365d+ (beehiiv P6 vs walk)", seg["P6"]["n"], dp["never_engaged_365d"]),
        ("never opened or clicked, 180d+, 20+ emails (P3 vs walk)", seg["P3"]["n"], dp["never_engaged_180d_20plus"]),
    ]
    out = [{"check": name, "beehiiv": a, "walk": b, "walk_vs_beehiiv_pct": pct_diff(b, a)} for name, a, b in pairs]
    (HERE / "cross_check_results.json").write_text(json.dumps(out, indent=2))
    for r in out:
        print(f"{r['check']}: beehiiv {r['beehiiv']:,} | walk {r['walk']:,} | {r['walk_vs_beehiiv_pct']}%")


if __name__ == "__main__":
    main()
