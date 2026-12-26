"""Render plan.md to reports/one_million_plan_2026-12-26.html.

    .venv/bin/python reports/one_million_plan_2026-12-26_src/build.py

plan.md holds every word, inputs.json every assumption, model.py the arithmetic. The Markdown names a figure as
{{key}} and `figures()` works it out, so every number that comes out of the model, or is used in more than one
place, is computed once. A measured fact quoted once with its source (a click count, a search volume) is typed in
plan.md, which is then its only home. The scored levers use the shared ideas format (reports/md_report.py); the
two charts use the marks of the Nov 27 growth report (its charts.py).
"""
import importlib.util
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPORTS = HERE.parent
sys.path.insert(0, str(REPORTS))
from md_report import IDEAS_CSS, IDEAS_EXTENSIONS, render_page, timestamp, with_badges  # noqa: E402


def load_module(name: str, path: Path):
    """Import a file under a name of its own (several report folders hold a model.py or a charts.py)."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


M = load_module("one_million_model", HERE / "model.py")
charts = load_module("net_growth_charts", REPORTS / "net_growth_diagnosis_2026-11-27_src" / "charts.py")

SRC = HERE / "plan.md"
OUT = REPORTS / "one_million_plan_2026-12-26.html"
TITLE = "One million subscribers in 2027"
PLACEHOLDER = re.compile(r"\{\{([a-z0-9_]+)\}\}")
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
CASE_NAMES = {"low": "Low", "mid": "Middle", "high": "High"}
QUARTER_ENDS = ((3, "March"), (6, "June"), (9, "September"), (12, "December"))

# The first four slots of the reference chart palette, in their fixed order, and a neutral for what is missing.
SERIES = ["var(--series-1)", "var(--series-2)", "var(--series-3)", "var(--series-4)"]
EXTRA_CSS = IDEAS_CSS + """
:root{--surface-1:#ffffff;--text-primary:#191919;--text-secondary:#666666;--axis:#c2c2c2;
  --series-1:#257de0;--series-2:#f47230;--series-3:#00b894;--series-4:#f2a600;--missing:#e7e7e7}
figure{margin:26px 0 18px}
figcaption{font-weight:600;font-size:15px;margin-bottom:8px}
.fig-note{font-size:13.5px;color:#666;margin:8px 0 0}
.seg-row{grid-template-columns:200px 1fr}
.numbers td:not(:first-child),.numbers th:not(:first-child){text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.short{border-left:4px solid #257de0;background:#f1f7fe;padding:.4rem 1.2rem;margin:1.2rem 0;border-radius:4px}
""" + charts.CSS + charts.TIP_CSS + "@media (max-width:640px){" + charts.MOBILE_CSS + "}"


# ---------- number formats ----------

def n(x) -> str:
    """Whole number with thousands separators."""
    return f"{round(x):,}"


def near(x, step) -> str:
    """x rounded to the nearest `step` (for figures quoted as 'about')."""
    return f"{round(x / step) * step:,}"


def money(x) -> str:
    """$148,000 -> $150,000; $1,561,616 -> $1.6 million."""
    if x >= 950_000:
        return f"${x / 1e6:.1f} million"
    return "$" + near(x, 10_000 if x >= 100_000 else 1_000)


def price(x) -> str:
    return f"${x:.2f}"


def table(header: list, rows: list) -> str:
    """A Markdown table."""
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    return "\n".join(lines + ["| " + " | ".join(row) + " |" for row in rows])


# ---------- the plan's numbers ----------

def runs(inp, curve, scales) -> dict:
    """Every model run the report quotes."""
    p, target = inp["paid"], inp["target"]
    cost = lambda case: (p["anchor_subs"], p["anchor_cost"], p["exponent"][case])  # noqa: E731
    need = M.paid_needed(inp, curve, scales, "mid", target)
    shown_subs = M.paid_subscribers(p["shown_tier"], *cost("mid"))
    tiers = []
    for budget in p["tiers"]:
        subs = M.paid_subscribers(budget, *cost("mid"))
        tiers.append({"budget": budget, "subs": subs,
                      "ends": {c: M.scenario(inp, curve, scales, c, paid_subs=subs)["end"] for c in M.CASES}})
    return {
        "base": M.scenario(inp, curve, scales),
        "cases": {c: M.scenario(inp, curve, scales, c) for c in M.CASES},
        "need": need,
        "quality_budgets": {c: M.paid_budget(need["quality"], *cost(c)) for c in M.CASES},
        "shown_subs": shown_subs,
        "shown": M.scenario(inp, curve, scales, "mid", paid_subs=shown_subs),
        "after_shown": M.paid_needed(inp, curve, scales, "mid", target, paid_subs=shown_subs),
        "on_track": M.scenario(inp, curve, scales, "mid", paid_subs=need["quality"]),
        "tiers": tiers,
    }


def figures(inp, curve, scales, r=None) -> dict:
    """Every number the plan quotes, as display strings."""
    r = r or runs(inp, curve, scales)
    b, p, f, facts = inp["baseline"], inp["paid"], inp["filler"], inp["facts"]
    target, start = inp["target"], b["start_list"]
    base, mid, need, after = r["base"], r["cases"]["mid"], r["need"], r["after_shown"]
    budgets = r["quality_budgets"]
    revenue_per_sub = facts["revenue_goal"] / start
    after_cleanup = start - facts["cleanup_groups_c_to_f"]
    out = {
        "target": n(target), "start": n(start), "gap_from_today": near(target - start, 1000),
        "net_2026": near(start - facts["list_2026_01_01"], 1000), "study_2026": near(facts["study_signups_2026"], 1000),
        "baseline_end": near(base["end"], 1000), "baseline_drop": near(start - base["end"], 1000),
        "inflow_jan": near(base["inflow"][0], 100), "inflow_dec": near(base["inflow"][-1], 100),
        "exits_jan": near(base["exits"][0], 100), "exits_dec": near(base["exits"][-1], 100),
        "inflow_year": near(sum(base["inflow"]), 1000), "exits_year": near(sum(base["exits"]), 1000),
        "low_end": near(r["cases"]["low"]["end"], 1000), "mid_end": near(mid["end"], 1000),
        "high_end": near(r["cases"]["high"]["end"], 1000),
        "mid_gross": near(sum(mid["gross"].values()), 1000), "avoided_mid": near(mid["avoided"], 1000),
        "avoided_low_month": n(inp["retention"]["low"]), "avoided_high_month": n(inp["retention"]["high"]),
        "mid_short": near(need["short"], 1000), "quality_subs": near(need["quality"], 1000),
        "quality_low": money(budgets["low"]), "quality_mid": money(budgets["mid"]), "quality_high": money(budgets["high"]),
        "quality_price_low": price(budgets["low"] / need["quality"]),
        "quality_price_mid": price(budgets["mid"] / need["quality"]),
        "quality_price_high": price(budgets["high"] / need["quality"]),
        "quality_opens": near(need["short"] * p["open_rate"], 1000),
        "quality_per_open": "$" + n(budgets["mid"] / (need["short"] * p["open_rate"])),
        "filler_subs": near(need["worldwide"], 1000), "filler_budget": money(need["worldwide"] * f["cost"]),
        "filler_cost": price(f["cost"]), "filler_opens": near(need["short"] * f["open_rate"], 1000),
        "filler_per_open": "$" + n(need["worldwide"] * f["cost"] / (need["short"] * f["open_rate"])),
        "shown_budget": money(p["shown_tier"]), "shown_subs": near(r["shown_subs"], 1000),
        "shown_price": price(p["shown_tier"] / r["shown_subs"]), "shown_end": near(r["shown"]["end"], 1000),
        "shown_short": near(after["short"], 1000), "mix_filler_subs": near(after["worldwide"], 1000),
        "mix_filler_budget": money(after["worldwide"] * f["cost"]),
        "mix_total": money(p["shown_tier"] + after["worldwide"] * f["cost"]),
        "test_budget": money(p["test_budget"]),
        "ads_per_day": f"{b['ads_per_month'] / M.MONTH_DAYS:.0f}",
        "cents_per_sub": f"{100 * revenue_per_sub:.0f}", "payback_years": f"{3 / revenue_per_sub:.0f}",
        "revenue_goal": "$" + n(facts["revenue_goal"]),
        "ads_multiple_low": f"{budgets['low'] / facts['ads_spend_2026']:.0f}",
        "ads_multiple_high": f"{budgets['high'] / facts['ads_spend_2026']:.0f}",
        "ads_spend_2026": "$" + n(facts["ads_spend_2026"]),
        "workspace_limit": n(facts["workspace_limit"]), "workspace_used": n(facts["workspace_used_2026_12_17"]),
        "workspace_room": near(facts["workspace_limit"] - facts["workspace_used_2026_12_17"], 1000),
        "dating_app_list": near(facts["dating_app_list"], 1000),
        "cleanup_n": n(facts["cleanup_groups_c_to_f"]), "after_cleanup": near(after_cleanup, 1000),
        "gap_after_cleanup": near(target - after_cleanup, 1000),
        "avg_opens": n(facts["avg_unique_opens"]), "opens_share": f"{100 * facts['avg_unique_opens'] / start:.0f}%",
        "opens_at_target": near(target * facts["avg_unique_opens"] / start, 1000),
    }
    out.update(tables(inp, r))
    return out


def tables(inp, r) -> dict:
    p, levers = inp["paid"], inp["levers"]
    budgets = table(
        ["Ad budget for the year", "Subscribers it buys", "Price each", "List on Dec 31: low", "Middle", "High"],
        [["$50 a day, as today", "in the baseline", "$2.63 to $2.95"] + [near(r["cases"][c]["end"], 1000) for c in M.CASES]]
        + [[money(t["budget"]), near(t["subs"], 1000), price(t["budget"] / t["subs"])]
           + [near(t["ends"][c], 1000) for c in M.CASES] for t in r["tiers"]])
    lever_rows = [[lever["name"]] + [n(r["cases"][c]["gross"][key]) for c in M.CASES] for key, lever in levers.items()]
    lever_rows.append(["**All nine**"] + [f"**{n(sum(r['cases'][c]['gross'].values()))}**" for c in M.CASES])
    lever_rows.append(["Exits avoided by the sending changes"] + [n(r["cases"][c]["avoided"]) for c in M.CASES])
    quarters = table(
        ["End of", "If nothing changes", "The plan, ads at $50 a day", f"The plan + {money(p['shown_tier'])} of ads",
         "On track for one million"],
        [[name] + [near(run["path"][month - 1], 1000) for run in (r["base"], r["cases"]["mid"], r["shown"], r["on_track"])]
         for month, name in QUARTER_ENDS])
    return {"table_budgets": budgets, "table_quarters": quarters,
            "table_levers": table(["New sign-ups in 2027", "Low", "Middle", "High"], lever_rows)}


# ---------- charts ----------

def figure(title: str, body: str, note: str) -> str:
    return f'<figure><figcaption>{title}</figcaption>{body}<p class="fig-note">{note}</p></figure>'


def chart_paths(inp, r) -> str:
    """The list month by month in 2027 under four runs."""
    start = inp["baseline"]["start_list"]
    series = [(name, [start] + run["path"], color) for (name, run), color in zip(
        (("If nothing changes", r["base"]), ("Plan, ads at $50 a day", r["cases"]["mid"]),
         (f"Plan + {money(inp['paid']['shown_tier'])} of ads", r["shown"]), ("On track for one million", r["on_track"])),
        SERIES)]
    svg = charts.lines(["Dec"] + MONTH_NAMES, series, height=340, sublabels=["2026", "2027"] + [""] * 11,
                       aria="Subscribers at the end of each month of 2027 under four versions of the plan")
    return figure("Subscribers at the end of each month of 2027", svg,
                  "Each line is one run of the model. The steps in the plan lines are the four launches (February, May, "
                  "August, November) and the June challenge. The top line buys, at today's quality, every subscriber "
                  "the plan lacks. 1000K is one million.")


def chart_bridge(inp, r) -> str:
    """What the million is made of, for three ad budgets (thousands of subscribers)."""
    target, base, mid = inp["target"], r["base"]["end"], r["cases"]["mid"]
    parts = [("base", "List if nothing changes", SERIES[0], "#ffffff"),
             ("sending", "Fewer people leaving", SERIES[1], "#191919"),
             ("levers", "Non-paid levers", SERIES[2], "#191919"),
             ("ads", "Extra ads", SERIES[3], "#191919"),
             ("missing", "Still missing", "var(--missing)", "#191919")]
    shown_tier = inp["paid"]["shown_tier"]
    top = r["tiers"][-1]
    rows = []
    for label, end in (("Ads stay at $50 a day", mid["end"]), (f"Plus {money(shown_tier)} of ads", r["shown"]["end"]),
                       (f"Plus {money(top['budget'])} of ads", top["ends"]["mid"])):
        values = {"base": base, "sending": mid["avoided"], "levers": mid["end"] - base - mid["avoided"],
                  "ads": end - mid["end"], "missing": max(0.0, target - end)}
        rows.append((label, f"ends at {near(end, 1000)}", {k: v / 1000 for k, v in values.items()}))
    body = charts.legend([(name, color) for _, name, color, _ in parts]) + charts.segmented_rows(rows, parts, unit=" thousand")
    return figure("What the million is made of, for three ad budgets (thousands of subscribers)", body,
                  "Middle estimates of every lever. Each bar is one million long; the grey part is what that version of "
                  "the plan does not reach.")


# ---------- the page ----------

def fill(md: str, values: dict) -> str:
    """Replace every {{key}}; an unknown key is an error, so a typo cannot ship as text."""
    return PLACEHOLDER.sub(lambda m: values[m.group(1)], md)


def build(md: str, inp, curve, scales, now=None) -> str:
    r = runs(inp, curve, scales)
    values = figures(inp, curve, scales, r)
    values.update(chart_paths=chart_paths(inp, r), chart_bridge=chart_bridge(inp, r))
    body = with_badges(fill(md, values)) + "\n\n" + charts.TIP_HTML + "\n"
    return render_page(body, TITLE, EXTRA_CSS, extensions=IDEAS_EXTENSIONS,
                       subtitle=f"{timestamp(now)} · Clearer Thinking · list figures read on {inp['as_of']}")


def main():
    OUT.write_text(build(SRC.read_text(), *M.load()))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
