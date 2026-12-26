"""Month-by-month model of the Clearer Thinking list in 2027, for the "one million subscribers" plan.

Pure functions, no network. The list at the end of a month is three things added up:

1. the people already on the list on Jan 1, who leave at a monthly rate that falls as the big 2026 cohorts age;
2. every later sign-up, kept in a monthly cohort that shrinks along a measured leaving curve;
3. exits avoided by sending changes (people of group 1 who would otherwise have left).

The leaving curve is the one measured in the Nov 27 net-growth diagnosis (organic sign-ups: a day-one loss, then a
rate per 100 per 30 days that falls with tenure). A lever whose sign-ups leave less often than organic ones (the
Who Attracts You study, ad sign-ups) uses the same curve with its rates scaled down by `leave_scales`.
"""
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
DIAGNOSIS = HERE.parent / "net_growth_diagnosis_2026-11-27_src" / "datapoints.json"
INPUTS = HERE / "inputs.json"
MONTHS = 12
MONTH_DAYS = 30
TENURE_ENDS = (("under 2 weeks", 14), ("2-4 weeks", 30), ("1-2 months", 60), ("2-4 months", 120),
               ("4-8 months", 240), ("8+ months", 10 ** 6))
CASES = ("low", "mid", "high")


# ---------- the leaving curve ----------

def measured_curve(group: str = "organic", path: Path = DIAGNOSIS) -> dict:
    """{"day_one": share lost before any email, "steps": [(tenure end in days, rate per 30 days as a share)]}."""
    d = json.loads(path.read_text())
    cells = {c["tenure"]: c["rate_30d"] / 100 for c in d["window"]["cells"] if c["group"] == group}
    return {"day_one": d["early_exit_shares_mature"][group]["before_any_email"],
            "steps": [(end, cells[name]) for name, end in TENURE_ENDS]}


def leave_scales(path: Path = DIAGNOSIS) -> dict:
    """How often each kind of sign-up leaves, as a multiple of organic sign-ups: the share no longer active among
    sign-ups 90+ days old, over the organic share. {"organic": 1.0, "study": ..., "ads": ..., "batches": ...}"""
    groups = {g["key"]: 100 - g["per_100"]["active"] for g in json.loads(path.read_text())["reader_yield_by_group"]}
    return {key: gone / groups["organic"] for key, gone in groups.items()}


def survival(curve: dict, days: float, scale: float = 1.0) -> float:
    """Share of a sign-up cohort still subscribed `days` after joining. `scale` multiplies every leaving rate
    and the day-one loss (1 = organic sign-ups, 0 = nobody ever leaves)."""
    if days <= 0:
        return 1.0
    share, start = 1 - scale * curve["day_one"], 0
    for end, rate in curve["steps"]:
        span = min(days, end) - start
        if span <= 0:
            break
        share *= math.exp(-scale * rate * span / MONTH_DAYS)
        start = end
    return share


def month_yield(curve: dict, months_since: int, scale: float = 1.0) -> float:
    """Share of a month's sign-ups still on the list at the end of the month that is `months_since` months after
    the one they joined in (0 = the joining month itself). Sign-ups arrive evenly through a month, so this is the
    average of the survival curve over the tenures the cohort holds on that day."""
    first = months_since * MONTH_DAYS
    return sum(survival(curve, first + d + 0.5, scale) for d in range(MONTH_DAYS)) / MONTH_DAYS


# ---------- inflow shapes ----------

def ramp(total: float, start_month: int, ramp_months: int = 1) -> list:
    """`total` sign-ups spread over months start_month..12 (1 = January): a straight climb over `ramp_months`
    months to a level that then holds. ramp_months = 1 means the full level from the first month."""
    if total == 0 or start_month > MONTHS:
        return [0.0] * MONTHS
    weights = [0.0] * MONTHS
    for m in range(start_month, MONTHS + 1):
        weights[m - 1] = min(1.0, (m - start_month + 1) / max(ramp_months, 1))
    return [total * w / sum(weights) for w in weights]


def events(by_month: dict) -> list:
    """Sign-ups that arrive in named months: {"5": 15000, "8": 25000} (1 = January)."""
    out = [0.0] * MONTHS
    for month, n in by_month.items():
        out[int(month) - 1] += n
    return out


def decaying(first_month: float, monthly_factor: float) -> list:
    """A flow that starts at `first_month` in January and is multiplied by `monthly_factor` each month."""
    return [first_month * monthly_factor ** m for m in range(MONTHS)]


def base_rates(start: float, settled: float, settle_month: int) -> list:
    """Monthly leaving rate of the people already on the list: `start` in January, falling in a straight line to
    `settled` in `settle_month`, flat afterwards."""
    return [settled if m >= settle_month else start + (settled - start) * (m - 1) / (settle_month - 1)
            for m in range(1, MONTHS + 1)]


# ---------- the projection ----------

def project(start_list: float, rates: list, cohorts: list, curve: dict, avoided: list = None) -> list:
    """List size at the end of each of the 12 months.
    cohorts: [(sign-ups per month, leave scale)]. avoided: exits avoided per month among the Jan 1 list."""
    avoided = avoided or [0.0] * MONTHS
    yields = {}
    out, base, kept = [], start_list, 0.0
    for k in range(MONTHS):
        base *= 1 - rates[k]
        kept += avoided[k]
        new = 0.0
        for inflow, scale in cohorts:
            for m in range(k + 1):
                if inflow[m]:
                    y = yields.setdefault((k - m, scale), month_yield(curve, k - m, scale))
                    new += inflow[m] * y
        out.append(base + kept + new)
    return out


# ---------- paid acquisition: what a budget buys ----------

def paid_cost(subscribers: float, anchor_subs: float, anchor_cost: float, exponent: float) -> float:
    """Cost per subscriber when buying `subscribers` a year: `anchor_cost` at `anchor_subs` a year, rising with
    volume by a power law (exponent 0 = flat price)."""
    if subscribers <= 0:
        return anchor_cost
    return anchor_cost * max(1.0, subscribers / anchor_subs) ** exponent


def paid_subscribers(budget: float, anchor_subs: float, anchor_cost: float, exponent: float) -> float:
    """Subscribers a yearly `budget` buys under `paid_cost` (its inverse)."""
    if budget <= anchor_subs * anchor_cost:
        return budget / anchor_cost
    return anchor_subs * (budget / (anchor_subs * anchor_cost)) ** (1 / (1 + exponent))


def paid_budget(subscribers: float, anchor_subs: float, anchor_cost: float, exponent: float) -> float:
    return subscribers * paid_cost(subscribers, anchor_subs, anchor_cost, exponent)


# ---------- the plan's scenarios ----------

def lever_inflow(lever: dict, case: str) -> list:
    """Sign-ups per month of one lever in one case, from its shape in inputs.json."""
    if lever["shape"] == "events":
        return events(lever[case])
    return ramp(lever[case], lever["start_month"], lever.get("ramp_months", 1))


def baseline_cohorts(inp: dict, scales: dict) -> list:
    b = inp["baseline"]
    steady = b["tools_per_month"] + b["other_per_month"] + b["ads_per_month"]
    return [([steady] * MONTHS, 1.0),
            (decaying(b["study_tail_first_month"], b["study_tail_monthly_factor"]), scales["study"])]


def avoided_exits(inp: dict, case: str) -> list:
    r = inp["retention"]
    per_month = r[case]
    return [0.0 if m < r["start_month"] else per_month * min(1.0, (m - r["start_month"] + 1) / r["ramp_months"])
            for m in range(1, MONTHS + 1)]


def paid_flow(inp: dict, subscribers: float) -> list:
    return ramp(subscribers, inp["paid"]["start_month"], inp["paid"]["ramp_months"])


def filler_flow(inp: dict, subscribers: float) -> list:
    return ramp(subscribers, inp["filler"]["start_month"], inp["filler"]["ramp_months"])


def scenario(inp: dict, curve: dict, scales: dict, case: str = None, paid_subs: float = 0.0,
             filler_subs: float = 0.0) -> dict:
    """One run of the year. case None = nothing changes (the baseline); "low", "mid" or "high" adds the sending
    changes and every lever at that estimate. paid_subs = ad sign-ups of today's quality bought on top,
    filler_subs = worldwide ad sign-ups. Returns the list by month and the parts that made it."""
    b = inp["baseline"]
    rates = base_rates(b["base_rate_start"], b["base_rate_settled"], b["base_rate_settle_month"])
    cohorts = baseline_cohorts(inp, scales)
    avoided = [0.0] * MONTHS
    gross = {}
    if case:
        avoided = avoided_exits(inp, case)
        for key, lever in inp["levers"].items():
            flow = lever_inflow(lever, case)
            gross[key] = sum(flow)
            cohorts.append((flow, scales[lever.get("leaves_like", "organic")]))
    if paid_subs:
        cohorts.append((paid_flow(inp, paid_subs), scales[inp["paid"]["leaves_like"]]))
    if filler_subs:
        cohorts.append((filler_flow(inp, filler_subs), inp["filler"]["leave_scale"]))
    path = project(b["start_list"], rates, cohorts, curve, avoided)
    inflow = [sum(flow[k] for flow, _ in cohorts) for k in range(MONTHS)]
    before = [b["start_list"]] + path[:-1]
    exits = [inflow[k] + avoided[k] - (path[k] - before[k]) for k in range(MONTHS)]   # people who left that month
    return {"path": path, "end": path[-1], "gross": gross, "avoided": sum(avoided), "inflow": inflow, "exits": exits}


def kept(curve: dict, flow: list, scale: float = 1.0) -> float:
    """How many of a year's sign-ups (`flow`, per month) are still on the list on Dec 31."""
    return project(0, [0.0] * MONTHS, [(flow, scale)], curve)[-1]


def paid_needed(inp: dict, curve: dict, scales: dict, case: str, target: float, paid_subs: float = 0.0) -> dict:
    """What it takes to end the year on `target` from the given case (plus `paid_subs` already bought): the ad
    sign-ups of today's quality, or the worldwide sign-ups. Zeros if the case is already there."""
    short = max(0.0, target - scenario(inp, curve, scales, case, paid_subs=paid_subs)["end"])
    quality = kept(curve, paid_flow(inp, 1.0), scales[inp["paid"]["leaves_like"]])
    worldwide = kept(curve, filler_flow(inp, 1.0), inp["filler"]["leave_scale"])
    return {"short": short, "quality": short / quality, "worldwide": short / worldwide,
            "quality_kept": quality, "worldwide_kept": worldwide}


def load() -> tuple:
    """(inputs, leaving curve, leave scales) of the real plan."""
    return json.loads(INPUTS.read_text()), measured_curve(), leave_scales()
