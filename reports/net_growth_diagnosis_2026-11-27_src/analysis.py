"""Why the newsletter's net subscriber growth goes negative: the exits and the inflow, measured.

    .venv/bin/python reports/net_growth_diagnosis_2026-11-27_src/analysis.py

Reads (all next to this file unless noted) and writes datapoints.json:
- data/subscriptions_now.jsonl   every 2026 subscription with its engagement stats (fetch_subscriptions.py)
- the Nov 18 snapshot of the same people (reports/subscribers_by_month_2026-11-18_src/data/subscriptions.jsonl)
- posts.json                     every email sent since Jul 2025 with its unsubscribes (fetch_posts.py)
- growth.json                    beehiiv's own daily subscribed / unsubscribed series
- funnel.json                    GA4 tool funnel and Search Console clicks by month (fetch_funnel.py)
- automation_stats.json          the welcome sequence's per-email numbers (beehiiv connector)

Where a subscriber came from is decided by ONE set of rules, the `bucket` function of the Nov 18 report
(reports/subscribers_by_month_2026-11-18_src/analysis.py), imported here as `rules`. This file only folds
its ten buckets into four groups and adds the measurements that report did not have.

Definitions used throughout
- A subscriber = a record whose status is not "invalid" or "pending" (the Nov 18 rule).
- Left = status "inactive" (unsubscribed by any route: a click, the preferences page, an automation).
- Emails received = beehiiv's `total_received` for that person (newsletters and automation emails).
- Reader = at least MIN_RECEIVED emails received and at least READER_OPEN_RATE of them opened.
  Apple Mail opens every email by itself, so "reader" overstates real reading; "never opened" does not.
- Window = the days between the two snapshots. A window exit is someone active in the first snapshot
  and inactive in the second, so it measures who is leaving NOW, by how long they had been subscribed.
"""
import importlib.util
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
OLD_DIR = ROOT / "reports" / "subscribers_by_month_2026-11-18_src"
NOW_FILE = HERE / "data" / "subscriptions_now.jsonl"
OLD_FILE = OLD_DIR / "data" / "subscriptions.jsonl"
WALK_META = HERE / "data" / "walk_meta.json"
OUT = HERE / "datapoints.json"
UTC = timezone.utc

sys.path.insert(0, str(ROOT))
import newsletter_editions as editions  # noqa: E402

_spec = importlib.util.spec_from_file_location("subscribers_by_month_rules", OLD_DIR / "analysis.py")
rules = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rules)

STUDY, ADS, ORGANIC, BATCHES = "study", "ads", "organic", "batches"
GROUP_OF_BUCKET = {
    rules.STUDY: STUDY,
    rules.ADS: ADS, rules.PARTNER_ADS: ADS,
    rules.TOOLS: ORGANIC, rules.FORMS: ORGANIC, rules.PODCAST: ORGANIC, rules.RECOMMENDATIONS: ORGANIC,
    rules.LEAF: BATCHES, rules.UPLOADS: BATCHES, rules.BACKLOG: BATCHES,
}
GROUP_LABELS = {STUDY: "Who Attracts You study", ADS: "Ads", ORGANIC: "Organic (tools, forms, podcast)",
                BATCHES: "Bulk uploads (Leaf and others)"}

MIN_RECEIVED = 4          # fewer emails than this says nothing about whether someone reads
READER_OPEN_RATE = 0.30
RECEIVED_BINS = ((0, 0, "0"), (1, 1, "1"), (2, 3, "2-3"), (4, 6, "4-6"), (7, 12, "7-12"),
                 (13, 24, "13-24"), (25, 10**9, "25+"))
TENURE_BANDS = ((0, 13, "under 2 weeks"), (14, 29, "2-4 weeks"), (30, 59, "1-2 months"),
                (60, 119, "2-4 months"), (120, 239, "4-8 months"), (240, 10**9, "8+ months"))
MATURE_DAYS = 90          # cohorts at least this old have had time to show their early exits
WHOLE_LIST_SHARE = 0.85   # a send reaching this share of the active list counts as whole-list
MIN_SEND = 20_000         # smaller sends (tests, workshop reminders) are left out of send rates
OPEN_BANDS = ((0.0, 0.10, "under 10%"), (0.10, 0.20, "10-20%"), (0.20, 0.30, "20-30%"), (0.30, 9.9, "30%+"))
FUNNEL_STEPS = ("Viewed Privacy Policy", "Accepted Privacy Policy", "Reached Email Ask", "Submitted Email")


# ---------- one record ----------

def compact(row: dict) -> dict:
    """A raw walk row reduced to what the measurements need. `tool` is the tool that created the
    subscriber when the record can tell (created after the tools began writing their list)."""
    sent, received, opened, clicked = (row.get("st") or [0, 0, 0, 0])[:4]
    tools = rules.tools_tried(row)
    knows_tool = rules.created(row) >= rules.TOOLS_FROM and bool(tools)
    bucket = rules.bucket(row)
    return {"id": row["id"], "status": row.get("status"), "created": row["created"], "bucket": bucket,
            "group": GROUP_OF_BUCKET[bucket], "tool": tools[0] if knows_tool else None,
            "received": received or 0, "opened": opened or 0}


def is_subscriber(rec: dict) -> bool:
    return rec["status"] not in rules.NOT_SUBSCRIBERS


def month_of(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=UTC).strftime("%Y-%m")


def band(value, bands) -> str:
    for low, high, label in bands:
        if low <= value <= high:
            return label
    raise ValueError(f"{value} fits no band")


def open_band(rate: float) -> str:
    for low, high, label in OPEN_BANDS:
        if low <= rate < high:
            return label
    raise ValueError(f"{rate} fits no band")


def reading(rec: dict) -> str:
    """never_opened / occasional / reader, or too_new with fewer than MIN_RECEIVED emails."""
    if rec["received"] < MIN_RECEIVED:
        return "too_new"
    if rec["opened"] == 0:
        return "never_opened"
    return "reader" if rec["opened"] / rec["received"] >= READER_OPEN_RATE else "occasional"


# ---------- the months ----------

def list_movement(subscribed_daily: dict, unsubscribed_daily: dict) -> list:
    """Per month: days covered, subscribed, unsubscribed and the net change, from beehiiv's daily series."""
    out = []
    for month in sorted(subscribed_daily):
        s, u = sum(subscribed_daily[month]), sum(unsubscribed_daily[month])
        out.append({"month": month, "days": len(subscribed_daily[month]), "subscribed": s,
                    "unsubscribed": u, "net": s - u})
    return out


def joined_by_month(recs, key="group") -> dict:
    """{month: {group (or bucket, with key="bucket"): subscribers created that month}}."""
    out = defaultdict(Counter)
    for r in recs:
        if is_subscriber(r):
            out[month_of(r["created"])][r[key]] += 1
    return {m: dict(c) for m, c in sorted(out.items())}


def early_exit_shares(exits: dict) -> dict:
    """From one group's exits_by_emails_received block: the share of all its sign-ups who left before
    any beehiiv email (0), within one (the day-1 welcome-sequence email), within three, and at all."""
    by = {b["emails"]: b["left"] for b in exits["bins"]}
    joined = exits["joined"]
    if not joined:
        return {"before_any_email": None, "within_1": None, "within_3": None, "ever": None}
    return {"before_any_email": round(by["0"] / joined, 4),
            "within_1": round((by["0"] + by["1"]) / joined, 4),
            "within_3": round((by["0"] + by["1"] + by["2-3"]) / joined, 4),
            "ever": round(exits["left"] / joined, 4)}


# ---------- what the sends cost ----------

def post_month(post: dict) -> str:
    return month_of(post["publish_ts"])


def monthly_send_load(posts: list, unsubscribed_by_month: dict) -> list:
    """Per month: emails delivered (sum of recipients over every send), the unsubscribes beehiiv books
    on those sends, that as a rate per 1,000 emails, the whole list's unsubscribes that month and the
    part of them no send accounts for (automations, the preferences page, late clicks on older sends)."""
    agg = defaultdict(lambda: {"sends": 0, "emails": 0, "send_unsubscribes": 0, "unique_opens": 0, "spam": 0})
    for p in posts:
        a = agg[post_month(p)]
        a["sends"] += p["recipients"] >= MIN_SEND
        a["emails"] += p["recipients"]
        a["send_unsubscribes"] += p["unsubscribes"]
        a["unique_opens"] += p["unique_opens"]
        a["spam"] += p["spam_reports"]
    out = []
    for month in sorted(agg):
        a = dict(agg[month])
        total = unsubscribed_by_month.get(month)
        a.update({"month": month,
                  "per_1000_emails": round(1000 * a["send_unsubscribes"] / a["emails"], 2) if a["emails"] else None,
                  "all_unsubscribes": total,
                  "outside_sends": total - a["send_unsubscribes"] if total is not None else None})
        out.append(a)
    return out


def day_editions(posts: list) -> list:
    """Sends of MIN_SEND+ recipients merged per US Eastern day, promotions apart from editions.

    beehiiv stores one send as two or three posts when it is split by variant or sending domain (two
    halves of the list an hour apart), so how much of the list an email reached can only be judged on
    the merged row. A promo and an edition on the same day stay separate. The subject is the largest
    part's; `publish_ts` the earliest part's."""
    groups = defaultdict(list)
    for p in posts:
        if p["recipients"] < MIN_SEND:
            continue
        day = datetime.fromtimestamp(p["publish_ts"], tz=UTC).astimezone(editions.SEND_TZ).strftime("%Y-%m-%d")
        groups[(day, editions.is_promo(p["subject"], p["title"]))].append(p)
    out = []
    for (day, promo), parts in sorted(groups.items()):
        biggest = max(parts, key=lambda p: p["recipients"])
        out.append({"date": day, "promo": promo, "subject": biggest["subject"], "title": biggest["title"],
                    "parts": len(parts), "publish_ts": min(p["publish_ts"] for p in parts),
                    **{k: sum(p[k] for p in parts) for k in ("recipients", "unique_opens", "unsubscribes", "spam_reports")}})
    return out


def send_kind(post: dict, list_size: int) -> str:
    """whole_list (reaches WHOLE_LIST_SHARE of the active list), segment, or small (under MIN_SEND)."""
    if post["recipients"] < MIN_SEND:
        return "small"
    return "whole_list" if post["recipients"] >= WHOLE_LIST_SHARE * list_size else "segment"


def send_rates(posts: list, key) -> list:
    """Sends of MIN_SEND+ recipients grouped by `key(post)`: how many, recipients, unsubscribes, and the
    unsubscribe rate per 1,000 recipients and per 1,000 unique opens (pooled, not an average of rates)."""
    agg = defaultdict(lambda: {"sends": 0, "recipients": 0, "unique_opens": 0, "unsubscribes": 0, "spam": 0})
    for p in posts:
        if p["recipients"] < MIN_SEND:
            continue
        a = agg[key(p)]
        a["sends"] += 1
        a["recipients"] += p["recipients"]
        a["unique_opens"] += p["unique_opens"]
        a["unsubscribes"] += p["unsubscribes"]
        a["spam"] += p["spam_reports"]
    out = []
    for k, a in agg.items():
        out.append({"key": k, **a,
                    "open_rate": round(a["unique_opens"] / a["recipients"], 4),
                    "per_1000_recipients": round(1000 * a["unsubscribes"] / a["recipients"], 2),
                    "per_1000_opens": round(1000 * a["unsubscribes"] / a["unique_opens"], 2) if a["unique_opens"] else None,
                    "unsubscribes_per_send": round(a["unsubscribes"] / a["sends"])})
    return sorted(out, key=lambda r: str(r["key"]))


OHI_NAME = re.compile(r"^\s*(\[[^\]]*\]\s*)?one helpful idea", re.I)
FAMILY_LABELS = {"ohi": "One Helpful Idea", "article": "Clearer Thinking: the weekly article",
                 "promo": "Clearer Thinking: launches, workshops, coaching, debrief, tests"}


def send_family(post: dict) -> str:
    """ohi, article or promo. One Helpful Idea is recognised by its internal title or subject (since
    Jul 2026 the main newsletter shares its sending domain, so the sender cannot tell them apart);
    everything else is a Clearer Thinking email: the weekly article, or a promo by the edition rules."""
    if OHI_NAME.search(post.get("title") or "") or OHI_NAME.search(post.get("subject") or ""):
        return "ohi"
    return "promo" if editions.is_promo(post.get("subject") or "", post.get("title") or "") else "article"


def unsubscribes_by_family(posts: list, start_ts: int, end_ts: int) -> dict:
    """For sends published in [start_ts, end_ts): per family, the number of sends of MIN_SEND+ recipients,
    emails delivered, unsubscribes and spam reports booked on them (test sends included in the sums),
    and unsubscribes per 1,000 emails."""
    out = {f: {"sends": 0, "emails": 0, "unsubscribes": 0, "spam": 0} for f in FAMILY_LABELS}
    for p in posts:
        if not start_ts <= p["publish_ts"] < end_ts:
            continue
        a = out[send_family(p)]
        a["sends"] += p["recipients"] >= MIN_SEND
        a["emails"] += p["recipients"]
        a["unsubscribes"] += p["unsubscribes"]
        a["spam"] += p["spam_reports"]
    for a in out.values():
        a["per_1000_emails"] = round(1000 * a["unsubscribes"] / a["emails"], 2) if a["emails"] else None
    return out


def automation_window(email: dict, window_start: str) -> dict:
    """How many of an automation email's all-time unsubscribes fall in the window that starts on
    `window_start` (ISO date) and runs to the pull. beehiiv gives the unsubscribes of an automation email
    all-time only, so the answer is exact in two cases and a range in the third:
    - first sent inside the window: all of them (exact);
    - last sent before the window: none (exact);
    - otherwise between a proportional share (all-time unsubscribes x emails delivered in the last three
      months / emails delivered all-time) and all of them. `email` carries unsubscribes, delivered,
      delivered_3m, first_sent_at and last_sent_at (ISO strings, None when never sent)."""
    unsub = email.get("unsubscribes") or 0
    first, last = email.get("first_sent_at"), email.get("last_sent_at")
    if not unsub or (last and last[:10] < window_start):
        return {"low": 0, "high": 0, "exact": True}
    if first and first[:10] >= window_start:
        return {"low": unsub, "high": unsub, "exact": True}
    delivered, recent = email.get("delivered") or 0, email.get("delivered_3m")
    if not delivered or recent is None:
        return {"low": 0, "high": unsub, "exact": False}
    return {"low": round(unsub * min(recent, delivered) / delivered), "high": unsub, "exact": False}


# ---------- who leaves ----------

def retention(recs, key) -> list:
    """Per `key(rec)`: subscribers who joined, how many are still active and how many left."""
    agg = defaultdict(lambda: {"joined": 0, "active": 0, "left": 0})
    for r in recs:
        if not is_subscriber(r):
            continue
        a = agg[key(r)]
        a["joined"] += 1
        a["active"] += r["status"] == "active"
        a["left"] += r["status"] == "inactive"
    return [{"key": k, **a, "left_share": round(a["left"] / a["joined"], 4)}
            for k, a in sorted(agg.items(), key=lambda kv: str(kv[0]))]


def exits_by_emails_received(recs) -> dict:
    """Per group, the people who left, binned by how many emails they had received when they left, with
    how many of them never opened one. `joined` is every subscriber of that group in `recs`."""
    out = {}
    for group in (STUDY, ADS, ORGANIC, BATCHES):
        members = [r for r in recs if r["group"] == group and is_subscriber(r)]
        leavers = [r for r in members if r["status"] == "inactive"]
        bins = Counter(band(r["received"], RECEIVED_BINS) for r in leavers)
        out[group] = {"joined": len(members), "left": len(leavers),
                      "bins": [{"emails": label, "left": bins.get(label, 0)} for _, _, label in RECEIVED_BINS],
                      "left_never_opened": sum(1 for r in leavers if r["opened"] == 0)}
    return out


def window_exits(old_status: dict, recs, old_asof_ts: int, window_days: float) -> dict:
    """Who left between the two snapshots, by group and by how long they had been subscribed.

    At risk = active in the old snapshot. Exit = inactive in the new one. `rate_30d` is exits per 100 at
    risk, scaled to 30 days. Also counts people who turned invalid (bounces) and old ids the new walk
    did not return (deleted, or a walk gap)."""
    cells = defaultdict(lambda: {"at_risk": 0, "exits": 0})
    turned_invalid, seen = 0, set()
    for r in recs:
        seen.add(r["id"])
        if old_status.get(r["id"]) != "active":
            continue
        tenure = (old_asof_ts - r["created"]) / 86400
        c = cells[(r["group"], band(int(max(tenure, 0)), TENURE_BANDS))]
        c["at_risk"] += 1
        c["exits"] += r["status"] == "inactive"
        turned_invalid += r["status"] in rules.NOT_SUBSCRIBERS
    rows = []
    for (group, tenure), c in cells.items():
        rows.append({"group": group, "tenure": tenure, **c,
                     "rate_30d": round(100 * c["exits"] / c["at_risk"] * 30 / window_days, 2)})
    order = {label: i for i, (_, _, label) in enumerate(TENURE_BANDS)}
    rows.sort(key=lambda r: (r["group"], order[r["tenure"]]))
    return {"window_days": round(window_days, 2), "cells": rows,
            "at_risk": sum(c["at_risk"] for c in cells.values()),
            "exits": sum(c["exits"] for c in cells.values()),
            "turned_invalid": turned_invalid,
            "missing_from_new_walk": sum(1 for i in old_status if i not in seen)}


def pooled_rate(cells: list, window_days: float, **match) -> dict:
    """Exits per 100 at risk per 30 days over the cells matching every key in `match`."""
    picked = [c for c in cells if all(c[k] == v for k, v in match.items())]
    at_risk, exits = sum(c["at_risk"] for c in picked), sum(c["exits"] for c in picked)
    return {"at_risk": at_risk, "exits": exits,
            "rate_30d": round(100 * exits / at_risk * 30 / window_days, 2) if at_risk else None}


# ---------- what the ones who stay are worth ----------

def reader_yield(recs, key, as_of_ts: int, min_age_days: int = MATURE_DAYS) -> list:
    """For sign-ups at least `min_age_days` old, per `key(rec)`: of every 100 who joined, how many are
    still subscribed and how many are readers / occasional / never opened an email."""
    agg = defaultdict(Counter)
    for r in recs:
        if not is_subscriber(r) or (as_of_ts - r["created"]) / 86400 < min_age_days:
            continue
        a = agg[key(r)]
        a["joined"] += 1
        if r["status"] == "active":
            a["active"] += 1
            a[reading(r)] += 1
    out = []
    for k, a in agg.items():
        j = a["joined"]
        out.append({"key": k, "joined": j, "active": a["active"],
                    "per_100": {s: round(100 * a[s] / j, 1) for s in ("active", "reader", "occasional", "never_opened", "too_new")}})
    return sorted(out, key=lambda r: -r["joined"])


# ---------- the arithmetic of a leaky list ----------

def breakeven_inflow(list_size: float, monthly_exit_rate: float) -> float:
    """New subscribers needed each month just to stay level."""
    return list_size * monthly_exit_rate


def equilibrium_list(monthly_inflow: float, monthly_exit_rate: float) -> float:
    """The list size at which a steady inflow equals the exits: inflow / exit rate."""
    return monthly_inflow / monthly_exit_rate


def project(list_size: float, monthly_inflow: float, monthly_exit_rate: float, months: int) -> list:
    """List size at the end of each of the next `months` months with a steady inflow and exit rate."""
    out = []
    for _ in range(months):
        list_size = list_size * (1 - monthly_exit_rate) + monthly_inflow
        out.append(round(list_size))
    return out


def monthly_exits(groups: dict) -> int:
    """Exits per 30 days over {name: (active subscribers, exits per 100 per 30 days)}."""
    return round(sum(active * rate / 100 for active, rate in groups.values()))


def old_base_rate(whole_list_exits: float, joiner_exits: int, old_base_active: int, window_days: float) -> float:
    """Exits per 100 per 30 days among people who subscribed before 2026: the whole list's exits in the
    window minus the 2026 joiners' exits, over the pre-2026 subscribers still active."""
    return round(100 * (whole_list_exits - joiner_exits) / old_base_active * 30 / window_days, 2)


def settled_net(list_size: float, routine_inflow: float, early_loss_share: float, settled_rate: float) -> int:
    """Net change per 30 days once every cohort has settled: the routine inflow, minus the share of it
    that leaves in its first months, minus `settled_rate` per 100 of the list."""
    return round(routine_inflow * (1 - early_loss_share) - list_size * settled_rate / 100)


# ---------- the inflow ----------

def normalise_page(path: str) -> str:
    """One spelling per tool page: no query string, no trailing slash, no .html."""
    path = path.split("?")[0].rstrip("/")
    return path[:-5] if path.endswith(".html") else (path or "/")


def funnel_by_month(ga4: dict, paid: bool = False, page: str = None) -> list:
    """Per month, the four funnel steps for paid or non-paid sessions (optionally one tool page), with
    the share of starters who reach the email ask and the share of those who submit."""
    out = []
    for month in sorted(ga4):
        steps = Counter()
        for r in ga4[month]:
            if r["paid"] == paid and (page is None or normalise_page(r["page"]) == page):
                steps[r["event"]] += r["count"]
        starts, reached, submitted = (steps[s] for s in FUNNEL_STEPS[1:])
        out.append({"month": month, "landed": steps[FUNNEL_STEPS[0]], "started": starts, "reached_ask": reached,
                    "submitted": submitted,
                    "start_to_ask": round(reached / starts, 3) if starts else None,
                    "ask_to_submit": round(submitted / reached, 3) if reached else None})
    return out


def search_clicks_by_month(gsc: dict, page: str = None, exclude: tuple = ()) -> dict:
    """Google clicks to the tools host per month; with `page`, to that tool only (top-25 pages a month);
    `exclude` removes pages (e.g. the study) from the host total."""
    out = {}
    for month in sorted(gsc):
        pages = Counter()
        for r in gsc[month]["tool_pages"]:
            pages[normalise_page(r["page"].split("programs.clearerthinking.org")[-1])] += r["clicks"]
        if page is not None:
            out[month] = pages.get(page, 0)
        else:
            out[month] = gsc[month]["tools_clicks"] - sum(pages.get(p, 0) for p in exclude)
    return out


def yield_per_click(clicks: dict, submitted: list, months: tuple) -> dict:
    """Emails submitted on a tool per Google click to it, for each of `months` ({month: ratio})."""
    by_month = {r["month"]: r["submitted"] for r in submitted}
    return {m: round(by_month[m] / clicks[m], 2) for m in months if clicks.get(m)}


def new_per_submitted(tool_signups: dict, submitted: list, study_submitted: list, months: tuple) -> dict:
    """New tool subscribers per non-paid "Submitted Email" event outside the study, per month: the
    share of email submissions that create a NEW beehiiv record (the rest are existing readers)."""
    total = {r["month"]: r["submitted"] for r in submitted}
    study = {r["month"]: r["submitted"] for r in study_submitted}
    return {m: round(tool_signups[m] / (total[m] - study.get(m, 0)), 2) for m in months}


# ---------- run ----------

def load_now() -> list:
    with NOW_FILE.open() as f:
        return [compact(json.loads(line)) for line in f]


def load_old_status() -> tuple:
    status, newest = {}, 0
    with OLD_FILE.open() as f:
        for line in f:
            row = json.loads(line)
            status[row["id"]] = row["status"]
            newest = max(newest, row["created"])
    return status, newest


def main():
    growth = json.loads((HERE / "growth.json").read_text())
    posts = json.loads((HERE / "posts.json").read_text())["posts"]
    funnel = json.loads((HERE / "funnel.json").read_text())
    meta = json.loads(WALK_META.read_text())
    old_dp = json.loads((OLD_DIR / "datapoints.json").read_text())
    auto_file = HERE / "automation_stats.json"
    automation = json.loads(auto_file.read_text()) if auto_file.exists() else None

    recs = load_now()
    old_status, old_newest = load_old_status()
    as_of = meta["as_of_ts"]
    # The Nov 18 walk ran newest-first for about 50 minutes; its newest record marks when it started.
    old_asof = old_newest
    window_days = (as_of - old_asof) / 86400

    movement = list_movement(growth["subscribed_daily"], growth["unsubscribed_daily"])
    unsub_by_month = {m["month"]: m["unsubscribed"] for m in movement}
    unsub_by_month.update({m: v[1] for m, v in growth["monthly_2025"].items()})

    # List size at the start of each month, to tell a whole-list send from a segment.
    start_size = {m["month"]: m["active_at_start"] for m in old_dp["list_movement"]}
    start_size.setdefault("2026-11", old_dp["list_movement"][-1]["active_at_start"])
    recent = [p for p in posts if post_month(p) >= "2026-08"]
    days = day_editions(posts)
    days_since_aug = [d for d in days if d["date"] >= "2026-08-01"]

    def kind(d):
        return send_kind(d, start_size[d["date"][:7]])

    # Records created once the tools wrote their list: only for these is the source group reliable.
    tagged = [r for r in recs if r["created"] >= rules.TOOLS_FROM.timestamp()]
    mature = [r for r in tagged if (as_of - r["created"]) / 86400 >= MATURE_DAYS]
    last_week = [r for r in recs if is_subscriber(r) and as_of - r["created"] <= 7 * 86400]
    window = window_exits(old_status, recs, old_asof, window_days)
    cells = window["cells"]
    joined = joined_by_month(recs)
    exits_mature = exits_by_emails_received(mature)
    # The whole list's unsubscribes over the window, from beehiiv's daily series: the full days strictly
    # inside it (low) and with both partial edge days added (high). 2026 joiners' exits sit inside it.
    nov = growth["unsubscribed_daily"]["2026-11"]
    first_day, last_day = (datetime.fromtimestamp(t, tz=UTC).day for t in (old_asof, as_of))
    whole_list_window = {"low": sum(nov[first_day:last_day - 1]), "high": sum(nov[first_day - 1:last_day]),
                         "days_in_series": len(nov)}
    since_oct = [d for d in days if d["date"] >= "2026-10-01" and d["recipients"] >= 200_000]
    dormant = min(since_oct, key=lambda d: d["unique_opens"] / d["recipients"])

    # What the measured rates add up to. Routine inflow = organic + ads over the 28 days before the walk.
    by_group = {g: pooled_rate(cells, window_days, group=g) for g in GROUP_LABELS}
    active_2026 = Counter(r["group"] for r in recs if r["status"] == "active")
    old_base = growth["active_at_walk"] - sum(active_2026.values())
    old_rates = {k: old_base_rate(whole_list_window[k] if k != "mid" else (whole_list_window["low"] + whole_list_window["high"]) / 2,
                                  window["exits"], old_base, window_days) for k in ("low", "mid", "high")}
    last_28 = Counter(r["group"] for r in recs if is_subscriber(r) and as_of - r["created"] <= 28 * 86400)
    routine_inflow = round((last_28[ORGANIC] + last_28[ADS]) * 30 / 28)
    early_loss = early_exit_shares(exits_mature[ORGANIC])["ever"]
    settled_low = pooled_rate(cells, window_days, tenure=TENURE_BANDS[-1][2])["rate_30d"]
    scenarios = {
        "old_base_active": old_base, "old_base_rate_30d": old_rates,
        "exits_now_30d": {k: monthly_exits({**{g: (active_2026[g], by_group[g]["rate_30d"]) for g in GROUP_LABELS},
                                            "old_base": (old_base, old_rates[k])}) for k in ("low", "mid", "high")},
        "exits_now_by_group_30d": {g: monthly_exits({g: (active_2026[g], by_group[g]["rate_30d"])}) for g in GROUP_LABELS},
        "routine_inflow_30d": routine_inflow,
        "study_tail_30d": round(last_28[STUDY] * 30 / 28),
        "early_loss_share": early_loss,
        "settled_rates": {"low": settled_low, "mid": old_rates["mid"], "high": old_rates["high"]},
        "settled_net_30d": {k: settled_net(growth["active_at_walk"], routine_inflow, early_loss, rate)
                            for k, rate in (("low", settled_low), ("mid", old_rates["mid"]), ("high", old_rates["high"]))},
        "november_pace_30d": {"unsubscribed": round(movement[-1]["unsubscribed"] * 30 / movement[-1]["days"]),
                              "subscribed": round(movement[-1]["subscribed"] * 30 / movement[-1]["days"])},
    }

    walk_day = datetime.fromtimestamp(as_of, tz=UTC).day
    this_month = joined[month_of(as_of)]
    nov_unsubscribed = sum(nov[:walk_day])
    steady_now = {"month": month_of(as_of), "through_day": walk_day, "organic": this_month.get(ORGANIC, 0),
                  "ads": this_month.get(ADS, 0), "study": this_month.get(STUDY, 0),
                  "batches": this_month.get(BATCHES, 0), "unsubscribed": nov_unsubscribed,
                  "net_with_ads": this_month.get(ORGANIC, 0) + this_month.get(ADS, 0) - nov_unsubscribed}
    funnel_all = funnel_by_month(funnel["ga4"], paid=False)
    funnel_upt = funnel_by_month(funnel["ga4"], paid=False, page="/personality-test")
    funnel_study = funnel_by_month(funnel["ga4"], paid=False, page="/who_attracts_you_study")
    clicks_upt = search_clicks_by_month(funnel["gsc"], page="/personality-test")
    bucket_months = joined_by_month(recs, key="bucket")
    # Months with full tags on the records, GA4 recording the UPT, and no wave spilling onto other tools.
    clean_months = ("2026-05", "2026-06", "2026-10")
    www_file = HERE / "www_traffic.json"

    dp = {
        "as_of": datetime.fromtimestamp(as_of, tz=UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "old_as_of": datetime.fromtimestamp(old_asof, tz=UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "records": len(recs),
        "active_now": growth["active_now"],
        "active_at_walk": growth["active_at_walk"],
        "group_labels": GROUP_LABELS,
        "list_movement": movement,
        "monthly_2025": growth["monthly_2025"],
        "steady_flow_to_oct": [m for m in old_dp["steady_flow"] if m["month"] < "2026-11"],
        "joined_by_month": joined,
        "joined_by_month_bucket": joined_by_month(recs, key="bucket"),
        "joined_last_7_days": dict(Counter(r["group"] for r in last_week)),
        "active_2026_joiners": dict(Counter(r["group"] for r in recs if r["status"] == "active")),
        "whole_list_unsubscribes_in_window": whole_list_window,
        "least_engaged_send": {**{k: dormant[k] for k in ("date", "subject", "recipients", "unique_opens", "unsubscribes", "spam_reports")},
                               "open_rate": round(dormant["unique_opens"] / dormant["recipients"], 4),
                               "per_1000_recipients": round(1000 * dormant["unsubscribes"] / dormant["recipients"], 2)},
        "send_load": monthly_send_load(posts, unsub_by_month),
        "send_rates_by_kind_since_aug": send_rates(days_since_aug, kind),
        "send_rates_by_promo_since_aug": send_rates(days_since_aug, lambda d: "promo" if d["promo"] else "edition"),
        "send_rates_by_open_band_since_aug": send_rates(recent, lambda p: open_band(p["unique_opens"] / p["recipients"])),
        "editions_since_oct": [
            {"date": d["date"], "subject": d["subject"], "promo": d["promo"], "parts": d["parts"],
             "recipients": d["recipients"], "unique_opens": d["unique_opens"], "unsubscribes": d["unsubscribes"],
             "spam": d["spam_reports"], "kind": kind(d),
             "share_of_list": round(d["recipients"] / start_size[d["date"][:7]], 3),
             "per_1000_recipients": round(1000 * d["unsubscribes"] / d["recipients"], 2)}
            for d in days if d["date"] >= "2026-10-01"],
        "retention_by_month_group": retention(recs, lambda r: (month_of(r["created"]), r["group"])),
        "exits_by_emails_received_mature": exits_mature,
        "early_exit_shares_mature": {g: early_exit_shares(v) for g, v in exits_mature.items()},
        "window": window,
        "window_by_group": by_group,
        "scenarios": scenarios,
        "window_by_tenure": {label: pooled_rate(cells, window_days, tenure=label) for _, _, label in TENURE_BANDS},
        "reader_yield_by_group": reader_yield(tagged, lambda r: r["group"], as_of),
        "reader_yield_by_tool": [r for r in reader_yield(
            [r for r in tagged if r["group"] == ORGANIC and r["tool"]], lambda r: r["tool"], as_of)
            if r["joined"] >= 300],
        "steady_flow_now": steady_now,
        "launch": old_dp["context"]["unique_traits_launch"],
        "study_signups_2026": sum(m.get(STUDY, 0) for m in joined.values()),
        "emails_per_subscriber_this_month": round(monthly_send_load(posts, unsub_by_month)[-1]["emails"] / growth["active_now"], 1),
        "funnel_not_paid": funnel_all,
        "funnel_upt_not_paid": funnel_upt,
        "search_clicks_tools_without_study": search_clicks_by_month(funnel["gsc"], exclude=("/who_attracts_you_study",)),
        "search_clicks_upt": clicks_upt,
        "search_days_last_month": funnel["gsc"][max(funnel["gsc"])]["days"],
        "upt_submitted_per_click": yield_per_click(clicks_upt, funnel_upt, ("2025-08", "2026-05", "2026-06", "2026-10", "2026-11")),
        "new_tool_subscribers_per_submitted": new_per_submitted(
            {m: bucket_months[m].get(rules.TOOLS, 0) for m in clean_months}, funnel_all, funnel_study, clean_months),
        "www_traffic": json.loads(www_file.read_text())["months"] if www_file.exists() else None,
        "automation": automation,
    }
    OUT.write_text(json.dumps(dp, indent=1))
    print(f"-> {OUT}")


if __name__ == "__main__":
    main()
