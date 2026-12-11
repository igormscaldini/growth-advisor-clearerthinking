"""Render plan.md to reports/beehiiv_cleanup_plan_2026-12-11.html.

    .venv/bin/python reports/beehiiv_cleanup_2026-12-11_src/build.py

plan.md holds every word and segments.json every count. The Markdown names a figure as {{key}} and `figures()` works it out from the JSON, so no count is typed twice and the sums in the text cannot drift from the counts. The scored options use the shared ideas format (reports/md_report.py).
"""
import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPORTS = HERE.parent
sys.path.insert(0, str(REPORTS))
from md_report import IDEAS_CSS, IDEAS_EXTENSIONS, render_page, timestamp, with_badges  # noqa: E402

SRC = HERE / "plan.md"
DATA = HERE / "segments.json"
OUT = REPORTS / "beehiiv_cleanup_plan_2026-12-11.html"
PLACEHOLDER = re.compile(r"\{\{([a-z0-9_]+)\}\}")
GROUPS = "ABCDEF"

# plan.md wraps its three hand-written tables in <div class="..." markdown="1"> so each can size its own columns.
EXTRA_CSS = IDEAS_CSS + """
.practice td:first-child{width:19%}
.practice td:last-child{width:15%}
.groups td:first-child{width:19%}
.groups td:nth-child(2),.groups td:nth-child(3){white-space:nowrap}
.groups td:last-child{width:16%}
.numbers td:first-child{width:38%}
.numbers td:not(:first-child){white-space:nowrap}
.update{border-left:4px solid #e8590c;background:#fff4e6;padding:.2rem 1.1rem;margin:1.2rem 0;border-radius:4px}
"""


def n(x):
    """Whole number with thousands separators."""
    return f"{round(x):,}"


def pct(part, whole, digits=1):
    return f"{100 * part / whole:.{digits}f}%"


def near(x, step):
    """x rounded to the nearest `step`, with thousands separators (for figures quoted as 'about')."""
    return f"{round(x / step) * step:,}"


def figures(d):
    """Every number the plan quotes, as display strings, worked out from segments.json."""
    active = d["P0"]["n"]
    g = {k: d[d["kept"][k]["probe"]]["n"] for k in GROUPS}             # people in each kept segment
    delivered = {k: d["kept_metrics"][k]["delivered"] for k in GROUPS}
    now = g["A"] + g["B"]
    email_first = g["C"] + g["D"] + g["E"] + g["F"]
    six = now + email_first
    after1 = active - now

    never = active - d["Q4"]["n"]
    never_in_plan = g["B"] + g["D"] + g["E"] + g["F"]
    a_never = d["P12"]["n"]

    ws = d["workspace"]
    others = sum(ws["other_publications_active"].values())
    ws_total = active + others

    st = d["stripe"]
    ed = d["context"]["last_whole_list_edition"]
    sun = d["context"]["june_2026_sunset_flow"]
    silent180_outside = (d["P10"]["n"] - d["P3"]["n"]) + (d["C_all"]["n"] - d["C"]["n"])
    buyers_b_to_f = sum(st[f"buyers_in_{k}"] for k in "BCDEF")

    f = {
        "active": n(active),
        "now": n(now), "now_pct": pct(now, active),
        "email_first": n(email_first), "email_first_pct": pct(email_first, active),
        "def": n(g["D"] + g["E"] + g["F"]),
        "rest": n(active - six), "rest_pct": pct(active - six, active),
        "after1": n(after1),
        "after2_low": near(after1 - email_first, 1000), "after2_high": near(after1 - 0.95 * email_first, 1000),
        "stay_low": near(0.01 * email_first, 100), "stay_high": near(0.05 * email_first, 100),
        # never opened or clicked, any tenure
        "never": n(never), "never_pct": pct(never, active),
        "ever_pct": pct(d["Q4"]["n"], active),
        "never_too_new": n(never - never_in_plan - a_never),
        "a_opened_once": n(g["A"] - a_never), "a_open_rate": f'{d["P1"]["lifetime_open_rate"]:.0f}%',
        # silence windows
        "silent_90": n(d["P14"]["n"]), "silent_90_pct": pct(d["P14"]["n"], active),
        "silent_180": n(d["P5"]["n"]),
        "silent_90_180": n(d["P14"]["n"] - d["P5"]["n"]),
        "silent180_outside": near(silent180_outside, 100),
        "f_window_never": n(d["P11"]["n"]),
        "b_import_floor": str(math.floor(100 * (1 - (d["P6"]["n"] - d["P15"]["n"]) / g["B"]))),
        "c_open_rate": f'{d["kept_metrics"]["C"]["lifetime_open_rate"]:.0f}%', "c_two": n(2 * g["C"]),
        "verified_clickers": n(d["K1"]["n"]), "verified_clickers_pct": pct(d["K1"]["n"], active),
        # mail providers that hide opens
        "priv_active": n(d["Q2"]["n"]), "priv_engaged_pct": pct(d["Q3"]["n"], d["Q2"]["n"], 0),
        "priv_core": n(d["Q1"]["n"]), "buyers_b_to_f": n(buyers_b_to_f), "tag_max": n(buyers_b_to_f + d["Q1"]["n"]),
        # workspace limit
        "ws_limit": n(ws["max_subscriptions"]), "ws_limit_nov": n(ws["max_subscriptions_on_2026_11_06"]),
        "ws_others": n(others), "ws_dating": n(ws["other_publications_active"]["Dating App"]),
        "ws_total": n(ws_total), "ws_pct": pct(ws_total, ws["max_subscriptions"]),
        "ws_headroom": n(ws["max_subscriptions"] - ws_total),
        "ws_after1": n(ws_total - now), "ws_after1_e": n(ws_total - now - g["E"]),
        "ws_after2": near(ws_total - now - 0.97 * email_first, 1000),
        # Stripe
        "buyers": n(st["buyer_addresses"]), "buyers_in_beehiiv": n(st["found_in_beehiiv"]),
        "buyers_active": n(st["active_in_beehiiv"]),
        "paying": n(st["current_paying_subscribers"]), "paying_engaged": n(st["current_paying_active_engaged"]),
        "paying_never_new": n(st["current_paying_active_never_opened_newer"]),
        "paying_inactive": n(st["current_paying_beehiiv_inactive"]), "paying_invalid": n(st["current_paying_beehiiv_invalid"]),
        "paying_unreachable": n(st["current_paying_beehiiv_inactive"] + st["current_paying_beehiiv_invalid"]),
        "paying_in_six": n(sum(st[f"paying_in_{k}"] for k in GROUPS)),
        # the last whole-list edition, and what its open rate would read without the cleanup groups
        "last_date": ed["date"], "last_opens": n(ed["unique_opens"]),
        "last_rate": pct(ed["unique_opens"], ed["recipients"]),
        "rate_without_b": pct(ed["unique_opens"], ed["recipients"] - g["B"]),
        "rate_without_all": pct(ed["unique_opens"], ed["recipients"] - g["B"] - email_first),
        "send_cut_pct": pct(email_first, ed["recipients"] - g["B"], 0),
        "goal_now": n(d["context"]["goal_avg_unique_opens"]), "goal_target": n(d["context"]["goal_target"]),
        "s1_sent": n(sun["email_1_sent"]), "s1_rate": f'{sun["email_1_open_rate"]}%',
        "s2_sent": n(sun["email_2_sent"]), "s2_rate": f'{sun["email_2_open_rate"]}%',
    }
    for k in GROUPS:
        low = k.lower()
        f[low] = n(g[k])
        f[f"{low}_pct"] = pct(g[k], active)
        f[f"{low}_avg"] = n(delivered[k] / g[k])
        f[f"{low}_delivered"] = n(delivered[k])
        f[f"buyers_in_{low}"] = n(st[f"buyers_in_{k}"])
    f.update(outcome_figures(d))
    return f


def outcome_figures(d):
    """What was done on 2026-12-11 (the update box on top of the plan); empty while nothing has been done."""
    o = d.get("outcome_2026_12_11")
    if not o:
        return {}
    ws = d["workspace"]
    ws_after = o["active_after_14_26_utc"] + sum(ws["other_publications_active"].values())
    return {
        "done_a": n(o["group_A_deleted"]), "done_b": n(o["group_B_unsubscribed"]),
        "done_total": n(o["group_A_deleted"] + o["group_B_unsubscribed"]),
        "active_after": n(o["active_after_14_26_utc"]),
        "ws_after_done": n(ws_after), "ws_free_done": n(ws["max_subscriptions"] - ws_after),
        "priv_in_b": n(d["AB"]["member_check"]["Q1_in_B"]),
    }


def fill(md, values):
    """Replace every {{key}}; an unknown key is an error, never a silent blank."""
    def sub(m):
        if m.group(1) not in values:
            raise KeyError(f"plan.md uses {{{{{m.group(1)}}}}} but figures() has no such figure")
        return values[m.group(1)]
    return PLACEHOLDER.sub(sub, md)


def plan_markdown():
    """plan.md with every figure filled in."""
    return fill(SRC.read_text(), figures(json.loads(DATA.read_text())))


def build():
    md = plan_markdown()
    title = md.splitlines()[0].lstrip("# ").strip()
    subtitle = (f"{timestamp()} · Clearer Thinking's beehiiv list, counted with beehiiv's own segment engine on 2026-12-11. "
                "A proposal: nobody has been removed.")
    OUT.write_text(render_page(with_badges(md), title, EXTRA_CSS, extensions=IDEAS_EXTENSIONS, subtitle=subtitle))
    return OUT


if __name__ == "__main__":
    print(build())
