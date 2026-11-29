"""Render reports/net_growth_diagnosis_2026-11-27.html from datapoints.json (+ cross_check_results.json).

    .venv/bin/python reports/net_growth_diagnosis_2026-11-27_src/build_report.py [--no-open]

Every number comes from datapoints.json (analysis.py); this file only words and draws them. The fixes in
FIXES are judgement: each one names the measurement it rests on and says which part is an assumption.
"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
from md_report import timestamp  # noqa: E402

import charts  # noqa: E402
from charts import esc  # noqa: E402

OUT = HERE.parent / "net_growth_diagnosis_2026-11-27.html"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
S1, S2 = "var(--series-1)", "var(--series-2)"
RAMP = [("reader", "Reader (opens 30%+)", "var(--ramp-1)", "#ffffff"),
        ("occasional", "Opens now and then", "var(--ramp-2)", "#ffffff"),
        ("never_opened", "Never opened an email", "var(--ramp-3)", "#0b0b0b"),
        ("left", "Left", "var(--ramp-4)", "#0b0b0b")]


def n(x) -> str:
    return f"{x:,.0f}"


def k(x) -> str:
    """7,539 -> 7.5k, for running text."""
    return f"{x / 1000:.1f}k".replace(".0k", "k")


def signed(x) -> str:
    return f"+{x:,.0f}" if x > 0 else f"{x:,.0f}".replace("-", "−")


def pct(x, digits=1) -> str:
    return f"{100 * x:.{digits}f}%"


def mon(month: str) -> str:
    return MONTHS[int(month[5:]) - 1]


def day(date: str) -> str:
    """2026-10-29 -> Oct 29."""
    return f"{MONTHS[int(date[5:7]) - 1]} {int(date[8:10])}"


def table(headers: list, rows: list, left_cols=(0,), caption: str = "") -> str:
    head = "".join(f'<th class="{"l" if i in left_cols else "r"}">{h}</th>' for i, h in enumerate(headers))
    body = "".join("<tr>" + "".join(f'<td class="{"l" if i in left_cols else "r"}">{c}</td>' for i, c in enumerate(r)) + "</tr>"
                   for r in rows)
    cap = f"<caption>{caption}</caption>" if caption else ""
    return f'<div class="table-wrap"><table>{cap}<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def figure(title: str, body: str, note: str = "") -> str:
    return (f'<figure><figcaption>{title}</figcaption>{body}'
            + (f'<p class="fig-note">{note}</p>' if note else "") + "</figure>")


def tile(label: str, value: str, note: str) -> str:
    return f'<div class="tile"><div class="tile-label">{label}</div><div class="tile-value">{value}</div><div class="tile-note">{note}</div></div>'


def fix_card(rank: int, f: dict) -> str:
    lay = f'<p class="lay"><b>In plain terms.</b> {f["lay"]}</p>' if f.get("lay") else ""
    return (f'<article class="fix"><div class="fix-head"><span class="score" title="Score out of 10">{f["score"]}<small>/10</small></span>'
            f'<h3>{rank}. {f["name"]}</h3></div><p>{f["what"]}</p>{lay}'
            f'<p><b>Strongest case for.</b> {f["pro"]}</p><p><b>Strongest case against.</b> {f["con"]}</p>'
            f'<p class="size"><b>What it is worth.</b> {f["size"]}</p></article>')


def build(dp: dict, checks: list) -> str:
    sc = dp["scenarios"]
    move = dp["list_movement"]
    flow = dp["steady_flow_to_oct"]
    now = dp["steady_flow_now"]
    load = [r for r in dp["send_load"] if r["month"] >= "2025-11"]
    nov_load = load[-1]
    kinds = {r["key"]: r for r in dp["send_rates_by_kind_since_aug"]}
    promo = {r["key"]: r for r in dp["send_rates_by_promo_since_aug"]}
    bands = {r["key"]: r for r in dp["send_rates_by_open_band_since_aug"]}
    dormant = dp["least_engaged_send"]
    win = dp["window"]
    by_group = dp["window_by_group"]
    organic_cells = [c for c in win["cells"] if c["group"] == "organic"]
    early = dp["early_exit_shares_mature"]["organic"]
    exits_org = dp["exits_by_emails_received_mature"]["organic"]
    yield_group = {r["key"]: r for r in dp["reader_yield_by_group"]}
    auto = dp["automation"]["emails"]
    clicks = dp["search_clicks_upt"]
    upt = {r["month"]: r for r in dp["funnel_upt_not_paid"]}
    funnel = dp["funnel_not_paid"]
    last_month = max(clicks)
    upt_30d = round(clicks[last_month] * 30 / dp["search_days_last_month"])
    per_click = dp["upt_submitted_per_click"]
    new_share = dp["new_tool_subscribers_per_submitted"]
    subs_per_click = round(per_click[last_month] * sum(new_share.values()) / len(new_share), 2)
    peak_month = max(clicks, key=clicks.get)
    low_month = min((m for m in clicks if m >= "2026-01"), key=clicks.get)
    www = dp["www_traffic"]
    nov_buckets = dp["joined_by_month_bucket"][now["month"]]
    whole = [e for e in dp["editions_since_oct"] if e["kind"] == "whole_list"]
    whole_nov = [e for e in whole if e["date"] >= "2026-11-01"]
    twice = [e for e in dp["editions_since_oct"] if e["subject"].startswith("The surprising timescales")]
    overlap = sum(e["recipients"] for e in twice) - dp["active_at_walk"]
    study_share = sc["exits_now_by_group_30d"]["study"] / sc["exits_now_30d"]["mid"]
    routine = sc["routine_inflow_30d"]
    routine_net = [(m["month"], m["net_with_ads"], m["ads"]) for m in flow] + [(now["month"], now["net_with_ads"], now["ads"])]
    first_negative = next(i for i, (_, net, _) in enumerate(routine_net) if net < 0)
    negative_run = routine_net[first_negative:]
    assert all(net < 0 for _, net, _ in negative_run), "the routine flow turned positive again: reword the lead"
    ad_months = routine_net[:first_negative]
    summer = sum(m["subscribed"] for m in move if m["month"] in ("2026-08", "2026-09", "2026-10"))
    per_click_range = sorted(per_click[m] for m in ("2025-08", "2026-05", last_month))
    more_spam = [e for e in dp["editions_since_oct"] if e["spam"] > dormant["spam_reports"]]
    spring = [r["per_1000_emails"] for r in load if "2026-03" <= r["month"] <= "2026-07"]
    autumn = [r["per_1000_emails"] for r in load if r["month"] >= "2026-08"]
    window_check = next(c["value"] for c in checks if c["check"].startswith("exit share in the window"))
    beehiiv_negative = [m for m in move if m["net"] < 0]
    tail_7d = round(dp["joined_last_7_days"].get("study", 0) * 30 / 7)
    big_news, iq, coach = auto[0]["stats"], auto[1]["stats"], auto[2]["stats"]
    footer_share = auto[0]["footer_link_clicks"]["distinct_subscribers_who_clicked"] / big_news["unique_clicks"]
    edition_rate = promo["edition"]["per_1000_recipients"] / 1000
    big_news_rate = big_news["unsubscribes"] / big_news["delivered"]
    saved_low, saved_high = 4 * dormant["unsubscribes"], 5 * dormant["unsubscribes"]
    early_saved = round(routine * early["within_3"] / 3)
    blog_users = sorted(v["www_post"][0] for m, v in www.items() if m in ("2026-05", "2026-06", "2026-07", "2026-11"))
    blog_low, blog_high = round(0.02 * blog_users[0], -1), round(0.03 * blog_users[-1], -1)
    back_to_peak = round((clicks[peak_month] - upt_30d) * subs_per_click, -2)
    ads_reader = (2.60 / (yield_group["ads"]["per_100"]["reader"] / 100), 3.0 / (yield_group["ads"]["per_100"]["reader"] / 100))
    batch_reader = (2 / (yield_group["batches"]["per_100"]["reader"] / 100), 3 / (yield_group["batches"]["per_100"]["reader"] / 100))
    launch = dp["launch"]
    passed = sum(1 for c in checks if c["ok"])

    # ---------- section 1: the months ----------
    month_rows = []
    for m in move:
        f = next((x for x in flow if x["month"] == m["month"]), None)
        if f:
            routine_m, net_m, est = f["organic"] + f["ads"], f["net_with_ads"], "≈" if f["estimated"] else ""
            label = mon(m["month"])
        else:
            routine_m, net_m, est = now["organic"] + now["ads"], now["net_with_ads"], ""
            label = f'{mon(m["month"])} 1-{now["through_day"]}'
        beehiiv_label = mon(m["month"]) + (f' 1-{m["days"]}' if not f else "")
        month_rows.append([beehiiv_label, n(m["subscribed"]), n(m["unsubscribed"]),
                           f'<span class="{"neg" if m["net"] < 0 else ""}">{signed(m["net"])}</span>',
                           est + n(routine_m) + (f' <small>({label})</small>' if not f else ""),
                           f'<span class="{"neg" if net_m < 0 else ""}">{est}{signed(net_m)}</span>'])
    chart_months = [mon(m["month"]) for m in flow] + [mon(now["month"])]
    chart1 = charts.columns(
        chart_months,
        [("Routine new subscribers (tools, forms, ads)", [m["organic"] + m["ads"] for m in flow] + [now["organic"] + now["ads"]], S1),
         ("People who left", [m["unsubscribed"] for m in flow] + [now["unsubscribed"]], S2)],
        aria="Routine new subscribers and people who left, per month in 2026. The table below has every value.",
        sublabels=[""] * len(flow) + [f'1-{now["through_day"]}'])

    # ---------- section 2: exits ----------
    load_rows = [[f'{mon(r["month"])} {r["month"][:4]}', n(r["emails"]), n(r["send_unsubscribes"]), f'{r["per_1000_emails"]:.1f}',
                  n(r["all_unsubscribes"]), n(max(r["outside_sends"], 0))] for r in load]
    chart2 = charts.columns(
        [mon(r["month"]) for r in load],
        [("Booked on a newsletter or promo email", [min(r["send_unsubscribes"], r["all_unsubscribes"]) for r in load], S1),
         ("Outside any send", [max(r["outside_sends"], 0) for r in load], S2)],
        stacked=True, cap="total",
        aria="People who left each month, split into exits booked on an email send and exits outside any send.",
        sublabels=[r["month"][:4] if i == 0 or r["month"].endswith("-01") else "" for i, r in enumerate(load)])
    edition_rows = [[day(e["date"]), esc(e["subject"][:48]) + (' <small>(promo or debrief)</small>' if e["promo"] else ""),
                     n(e["recipients"]), pct(e["share_of_list"], 0), pct(e["unique_opens"] / e["recipients"], 0),
                     n(e["unsubscribes"]), f'{e["per_1000_recipients"]:.1f}', n(e["spam"])]
                    for e in dp["editions_since_oct"]]
    group_rows = []
    for g in ("study", "organic", "ads", "batches"):
        group_rows.append([dp["group_labels"][g] + " (joined in 2026)", n(dp["active_2026_joiners"][g]), n(by_group[g]["exits"]),
                           f'{by_group[g]["rate_30d"]:.1f}', n(sc["exits_now_by_group_30d"][g])])
    old_low, old_high = (round(sc["old_base_active"] * sc["old_base_rate_30d"][x] / 100, -2) for x in ("low", "high"))
    group_rows.append(["Subscribed before 2026 <small>(estimated by subtraction)</small>", n(sc["old_base_active"]),
                       f'{n(dp["whole_list_unsubscribes_in_window"]["low"] - win["exits"])} to {n(dp["whole_list_unsubscribes_in_window"]["high"] - win["exits"])}',
                       f'{sc["old_base_rate_30d"]["low"]:.1f} to {sc["old_base_rate_30d"]["high"]:.1f}',
                       f'{n(old_low)} to {n(old_high)}'])
    chart3 = charts.columns([c["tenure"] for c in organic_cells], [("Organic sign-ups", [c["rate_30d"] for c in organic_cells], S1)],
                            cap="all", fmt=lambda v: f"{v:.1f}", height=250,
                            aria="Organic subscribers leaving per 100 per 30 days, by how long they had been subscribed.",
                            unit=" per 100 per 30 days")
    per_100 = [round(100 * b["left"] / exits_org["joined"], 1) for b in exits_org["bins"]]
    chart4 = charts.columns([b["emails"] for b in exits_org["bins"]], [("Organic sign-ups who left", per_100, S1)],
                            cap="all", fmt=lambda v: f"{v:.1f}", height=250,
                            aria="Of every 100 organic sign-ups, how many left after receiving this many emails.",
                            unit=" of every 100 sign-ups")
    auto_rows = [[f'Day {e["sent_on_day_after_signup"]}', esc(e["subject_line"]), n(e["stats"]["delivered"]),
                  pct(e["stats"]["unique_opens"] / e["stats"]["delivered"], 0), n(e["stats"]["unsubscribes"]),
                  pct(e["stats"]["unsubscribes"] / e["stats"]["delivered"], 2)] for e in auto[:3]]

    # ---------- section 3: what a sign-up is worth ----------
    def outcome(r):
        p = r["per_100"]
        return {"reader": p["reader"], "occasional": p["occasional"], "never_opened": p["never_opened"],
                "left": round(100 - p["active"], 1), "too_new": p["too_new"]}

    seg_names = {"batches": "Partner batches (mostly Leaf)", "organic": "Organic (tools, forms)", "study": "Who Attracts You study", "ads": "Ads"}
    seg_rows = [(seg_names[g],
                 f'{n(yield_group[g]["joined"])} sign-ups', outcome(yield_group[g])) for g in ("batches", "organic", "study", "ads")]
    seg = charts.segmented_rows(seg_rows, RAMP, unit=" of every 100 sign-ups")
    seg_table = table(["Source", "Sign-ups", "Readers", "Now and then", "Never opened", "Left"],
                      [[label, note.split()[0], f'{v["reader"]:.0f}', f'{v["occasional"]:.0f}', f'{v["never_opened"]:.0f}', f'{v["left"]:.0f}']
                       for label, note, v in seg_rows])
    tool_rows = [[esc(r["key"].title()), n(r["joined"]), f'{r["per_100"]["reader"]:.0f}', f'{r["per_100"]["occasional"]:.0f}',
                  f'{r["per_100"]["never_opened"]:.0f}', f'{100 - r["per_100"]["active"]:.0f}'] for r in dp["reader_yield_by_tool"]]

    # ---------- section 4: inflow ----------
    f_months = [r["month"] for r in funnel]
    chart5 = charts.lines(
        [mon(m) for m in f_months],
        [("Google clicks", [clicks[m] for m in f_months], S1),
         ("Emails submitted", [upt[m]["submitted"] for m in f_months], S2)],
        aria="Ultimate Personality Test: Google clicks and emails submitted per month, August 2025 to November 2026.",
        sublabels=[m[:4] if i == 0 or m.endswith("-01") else "" for i, m in enumerate(f_months)])
    recent = [r for r in funnel if r["month"] >= "2026-05"]
    gate_low, gate_high = min(r["ask_to_submit"] for r in recent), max(r["ask_to_submit"] for r in recent)
    reach_low, reach_high = min(r["start_to_ask"] for r in recent), max(r["start_to_ask"] for r in recent)

    # ---------- section 5: arithmetic ----------
    scen_rows = [
        ["Now, with the study's tail", f'{n(routine)} + {n(tail_7d)} (tail, last 7 days\' pace)',
         f'{n(sc["exits_now_30d"]["low"])} to {n(sc["exits_now_30d"]["high"])}',
         f'{signed(routine + tail_7d - sc["exits_now_30d"]["high"])} to {signed(routine + tail_7d - sc["exits_now_30d"]["low"])}'],
        ["Tail gone, summer sign-ups still settling", n(routine),
         f'{n(sc["exits_now_30d"]["low"])} to {n(sc["exits_now_30d"]["high"])}',
         f'{signed(routine - sc["exits_now_30d"]["high"])} to {signed(routine - sc["exits_now_30d"]["low"])}'],
        ["Everyone settled (spring 2027 on)", n(routine),
         f'{sc["settled_rates"]["low"]:.1f} to {sc["settled_rates"]["high"]:.1f} per 100 of the list, plus {pct(sc["early_loss_share"], 0)} of each month\'s sign-ups',
         f'{signed(sc["settled_net_30d"]["high"])} to {signed(sc["settled_net_30d"]["low"])} <small>(middle {signed(sc["settled_net_30d"]["mid"])})</small>'],
    ]

    fixes = [
        {"score": 9, "name": "Readers-first sending",
         "what": "Send the routine editions (One Helpful Idea and the weekly article) only to people who opened or clicked in the last 90 days or joined in the last 30. Everyone else moves to a slow lane: one best-of email a month, then a \"still want this?\" email, then inactive. Never delete.",
         "pro": f'The one email that went only to the least-engaged block ({day(dormant["date"])}, {n(dormant["recipients"])} people) was opened by {pct(dormant["open_rate"])} of them and cost {n(dormant["unsubscribes"])} unsubscribes and {dormant["spam_reports"]} spam complaints. Every whole-list email carries that block, and November had {len(whole_nov) + 1} of them counting the half-list pass on Nov 14. Leaving the block out costs about {n(round(dormant["unique_opens"], -2))} opens per email, {pct(dormant["unique_opens"] / (kinds["whole_list"]["unique_opens"] / kinds["whole_list"]["sends"]), 0)} of what a whole-list email gets, and removes the spam complaints, which Gmail weighs heavily.',
         "con": "It improves the count by no longer asking non-readers whether they want to stay, so the audience is no bigger. It trims the opens-per-campaign goal by a few percent. And the win-back step will, by design, take tens of thousands of dormant records off the list when it runs. The saving rests on one send.",
         "size": f'About {n(round(saved_low, -2))} to {n(round(saved_high, -2))} fewer exits a month (4 to 5 whole-list emails x {n(dormant["unsubscribes"])}), which is more than the settled gap of about {n(round(-sc["settled_net_30d"]["mid"], -2))}.'},
        {"score": 9, "name": "Count readers, not records",
         "what": "Make the growth number \"net readers per month\" (people who opened or clicked in the last 90 days: gained minus lost), shown next to opens per campaign. Keep list size as a secondary figure.",
         "lay": "The list total counts everyone who has not clicked unsubscribe, including people who have never opened one email. A reader count only moves when the audience really changes.",
         "pro": f'The list total rewards the wrong things. The study added {n(round(dp["study_signups_2026"], -3))} records; of every 100, {yield_group["study"]["per_100"]["never_opened"]:.0f} never opened an email and {100 - yield_group["study"]["per_100"]["active"]:.0f} have left, and those exits are what makes the recent months look bad. A correct clean-up (fix 1) would make the total look far worse while nothing real changed. It costs one beehiiv segment and one dashboard card.',
         "con": "It changes what you watch, not what happens. Sponsors and the team quote list size. Opens are inflated by Apple Mail, which opens every email by itself, so \"reader\" is generous.",
         "size": "No subscribers by itself. It removes the incentive that makes fixes 1, 4 and 10 look like losses."},
        {"score": 8, "name": "A sign-up box on every article",
         "what": f'Between {n(round(blog_users[0], -2))} and {n(round(blog_users[-1], -2))} people a month read articles on the site in a normal month, and the article page has no email field at all: a recent article rendered in Chrome on desktop and phone shows only a "Subscribe" link in the menu. Add one box after the intro and one at the end ("Get one idea like this every week"), using the same embed as the sponsor boxes.',
         "pro": f'These visitors came for the writing, which is what the newsletter is, so they should read more than tool-takers do. It is a day of work. Sign-up forms of every kind brought {n(nov_buckets.get("forms", 0))} subscribers in November, workshops included.',
         "con": "The 2 to 3% conversion is my assumption, not a measurement. Part of the article traffic is existing subscribers arriving from the newsletter. A Wix embed is an iframe and needs checking on phones.",
         "size": f'About +{n(blog_low)} to +{n(blog_high)} a month at 2 to 3% of article readers.'},
        {"score": 8, "name": "Rebuild the first 30 days",
         "what": f'Today a new subscriber gets three sales emails: "Big news" (coaching) on day 1, "Does IQ actually matter?" on day 14, "Should you have a life coach?" on day 28. Replace them with a welcome from Spencer on day 0 (what arrives, how often, a one-click choice between weekly and everything), a best-of matched to the tool they took on day 3 (the copy written on Oct 28 already exists), and the coaching offer no earlier than day 21. Run it as an A/B branch for four weeks.',
         "pro": f'New subscribers leave five to ten times faster than settled ones: {organic_cells[0]["rate_30d"]:.1f} per 100 per month in the first two weeks against {organic_cells[-1]["rate_30d"]:.1f} after eight months. {pct(early["within_3"])} of organic sign-ups are gone within three emails. "Big news" loses {pct(big_news_rate, 2)} of the people it reaches, {big_news_rate / edition_rate:.1f} times a normal edition, and {pct(big_news["unsubscribes"] / big_news["unique_opens"], 0)} of those who open it.',
         "con": "The effect on the count is modest. Moving the coaching pitch later may cost a few coaching leads, although " + pct(footer_share, 0) + " of the people who click in \"Big news\" click the footer preferences link, not the offer.",
         "size": f'About +{n(round(early_saved, -1))} a month if a third of the exits in the first three emails are avoided. The larger prize is readers: today only {yield_group["organic"]["per_100"]["reader"]:.0f} of 100 organic sign-ups become one.'},
        {"score": 8, "name": "Win back the personality-test searches",
         "what": f'Already goal 3. Google clicks to the Ultimate Personality Test fell from {n(clicks[peak_month])} in {mon(peak_month)} {peak_month[:4]} to {n(clicks[low_month])} in {mon(low_month)} {low_month[:4]} and are back to a pace of about {n(round(upt_30d, -2))} a month since the title fix of Oct 21. Keep going on the non-US ranking and the page speed.',
         "pro": f'It is the largest organic source, and its yield is stable: {per_click_range[0]:.2f} to {per_click_range[-1]:.2f} emails submitted per Google click in {mon(peak_month)} {peak_month[:4]}, May and November alike. Its sign-ups read slightly more than average.',
         "con": "Ranking is not in your hands. The per-click yield assumes the test's other traffic moves with search.",
         "size": f'About {subs_per_click:.1f} new subscribers per extra Google click, so returning to the {mon(peak_month)} {peak_month[:4]} level is worth about +{n(back_to_peak)} a month.'},
        {"score": 7, "name": "A launch every quarter",
         "what": f'The Unique Traits Test launch ({day(launch["first"])} to {day(launch["last"])}) brought {n(launch["subscribers"])} new subscribers in four days. Plan one launch a quarter, each with a shareable result card.',
         "pro": "It is a growth lever CT controls, and it has worked. One launch covers two to three months of the settled gap.",
         "con": f'A tool takes weeks of the team\'s time. It is a spike, not a slope. Launch sign-ups read a little less ({next((r["per_100"]["reader"] for r in dp["reader_yield_by_tool"] if r["key"] == "unique traits test"), 0):.0f} readers per 100 for Unique Traits).',
         "size": f'About +{n(round(launch["subscribers"] / 3, -2))} a month averaged over a quarter.'},
        {"score": 7, "name": "Buy opted-in batches, not ad clicks",
         "what": "Extend the Leaf model: a partner sends people who explicitly asked for the newsletter, at $2 to $3 each.",
         "pro": f'It is the best source measured: {yield_group["batches"]["per_100"]["reader"]:.0f} readers per 100 sign-ups against {yield_group["organic"]["per_100"]["reader"]:.0f} for organic and {yield_group["ads"]["per_100"]["reader"]:.0f} for ads. That is about ${batch_reader[0]:.0f} to ${batch_reader[1]:.0f} per reader, against ${ads_reader[0]:.0f} to ${ads_reader[1]:.0f} for ads.',
         "con": f'A small sample ({n(yield_group["batches"]["joined"])} people, mostly one Leaf batch). It depends on finding more partners like Leaf. They still leave at the same rate as everyone else.',
         "size": "+800 to +2,400 per batch, going by the three Leaf batches of 2026."},
        {"score": 7, "name": "Fewer emails to the same person",
         "what": f'Stop second passes of the same article, cap any one person at two emails a week including promotions, and offer "weekly only" on the preferences page as the alternative to unsubscribing. The March survey already said weekly is the cadence readers want.',
         "pro": f'Exits follow emails delivered: {min(r["per_1000_emails"] for r in load[-4:]):.1f} to {max(r["per_1000_emails"] for r in load[-4:]):.1f} per 1,000 every month since August. November sent {dp["emails_per_subscriber_this_month"]} emails per subscriber. The happiness article went to {n(twice[0]["recipients"])} people on Nov 14 and to {n(twice[1]["recipients"])} on Nov 16: with a list of {n(dp["active_at_walk"])}, at least {n(round(overlap, -3))} people received it twice, and the second pass cost {n(twice[1]["unsubscribes"])} subscribers.',
         "con": "Fewer sends mean fewer opens and fewer sponsor impressions. The two-pass pattern may be a deliberate subject-line test.",
         "size": f'About {n(round(kinds["whole_list"]["unsubscribes_per_send"], -2))} subscribers kept for every whole-list email not sent.'},
        {"score": 7, "name": "Find out whether Gmail is hiding the emails",
         "what": "Set up Google Postmaster Tools on both sending domains (free, one DNS record each) and read the spam rate and reputation. This was recommendation 2 of the Nov 9 report.",
         "lay": "A large share of new subscribers never open anything. Either they did not want the emails or the emails never reached their inbox. Postmaster Tools is Gmail's own report of how it treats your mail, and it tells you which.",
         "pro": f'{yield_group["organic"]["per_100"]["never_opened"]:.0f} of 100 organic sign-ups and {yield_group["study"]["per_100"]["never_opened"]:.0f} of 100 study sign-ups have never opened one email. If inbox placement is part of the cause, fixing it is worth more than any acquisition idea, because those people are already on the list.',
         "con": "It may show nothing that can be fixed quickly. Reputation is repaired by weeks of disciplined sending, which is fix 1.",
         "size": f'Unknown until measured. The pool is about {n(round(routine * yield_group["organic"]["per_100"]["never_opened"] / 100, -2))} never-openers in each month\'s routine sign-ups.'},
        {"score": 5, "name": "Say \"newsletter\" at the email gate",
         "what": "The tools ask for an email \"so we can email your customized report\" and mention \"occasional updates\". Offer a real choice instead: the report only, the weekly idea, or everything.",
         "pro": f'{pct(gate_low, 0)} to {pct(min(gate_high, 1), 0)} of the people who reach the gate submit an email, so in practice it is not a choice, and what follows is {dp["emails_per_subscriber_this_month"]} emails a month. An honest gate means fewer never-openers, fewer early exits and a better sender reputation.',
         "con": "Gross sign-ups will fall, perhaps by a third or more, so the list total gets worse before it gets better. The subscribe step is a shared GuidedTrack program (read in the Rationality test, presumably the same in every tool).",
         "size": "Negative on the count, positive on readers. Only worth doing after fix 2."},
        {"score": 4, "name": "Buy the gap with ads",
         "what": "Raise the Google Ads budget until sign-ups cover the exits.",
         "pro": "It is the only lever that scales on demand, and it is what made February to April positive.",
         "con": f'The worst reader yield of any source ({yield_group["ads"]["per_100"]["reader"]:.0f} per 100, so ${ads_reader[0]:.0f} to ${ads_reader[1]:.0f} per reader). It stops the day the budget stops.',
         "size": f'About ${n(round(-sc["settled_net_30d"]["mid"] * 2.8, -2))} a month to cover the settled gap at $2.60 to $3 per subscriber, and about ${n(round((sc["exits_now_30d"]["mid"] - routine) * 2.8, -3))} a month to cover today\'s.'},
        {"score": 3, "name": "Double opt-in or referral rewards",
         "what": "Ask every new subscriber to confirm by email, or reward readers for referrals.",
         "pro": "Double opt-in gives the cleanest list. Referrals are free when they work.",
         "con": "Double opt-in would cut sign-ups sharply on a list whose total is already falling. Referral programs need readers who recommend you, and the March survey's NPS was minus 5.",
         "size": "Leave both alone for now."},
    ]
    fixes.sort(key=lambda f: -f["score"])

    seg_legend = charts.legend([(name, color) for _, name, color, _ in RAMP])
    note_seg = ('Reader = opened 30% or more of at least 4 emails. Apple Mail opens every email by itself, so readers are '
                'overstated; "never opened" is not.')
    note_upt = ('Search Console clicks and GA4 "Submitted Email" events in non-paid sessions. GA4 recorded nothing on this page '
                'from Jul 22 to Aug 10, 2026, so July and August emails read low. November is partial.')
    html_parts = [f"""
<header>
<p class="eyebrow">Clearer Thinking newsletter</p>
<h1>Why net subscriber growth goes negative, and what would fix it</h1>
<p class="sub">{timestamp()} · subscriber records as of {dp["as_of"]} · sends and daily totals through Nov 28, 2026</p>
</header>

<section>
<h2>The short answer</h2>
<p class="lead">It is not some months. With the one-off events taken out, the routine flow of new subscribers has been below the exits in every month since {mon(negative_run[0][0])}, {len(negative_run)} in a row. {mon(ad_months[0][0])} to {mon(ad_months[-1][0])} stayed above water only while ads brought {n(round(min(a for _, _, a in ad_months), -2))} to {n(round(max(a for _, _, a in ad_months), -2))} sign-ups a month (they bring about {n(round(now["ads"], -2))} now). The months that grew a lot were events: the Unique Traits launch and the three waves of the Who Attracts You study.</p>
<div class="tiles">
{tile("Routine sign-ups", n(round(routine, -2)), "per 30 days: tools, forms and ads, last 28 days")}
{tile("People leaving now", n(round(sc["exits_now_30d"]["mid"], -2)), f'per 30 days ({k(sc["exits_now_30d"]["low"])} to {k(sc["exits_now_30d"]["high"])}); November is running at {k(sc["november_pace_30d"]["unsubscribed"])}')}
{tile("Settled no-event month", signed(round(sc["settled_net_30d"]["mid"], -2)), f'expected from spring 2027 ({signed(round(sc["settled_net_30d"]["high"], -2))} to {signed(round(sc["settled_net_30d"]["low"], -2))})')}
{tile("Readers per 100 sign-ups", f'{yield_group["organic"]["per_100"]["reader"]:.0f}', f'organic; {100 - yield_group["organic"]["per_100"]["active"]:.0f} leave, {yield_group["organic"]["per_100"]["never_opened"]:.0f} never open an email')}
</div>
<ol class="findings">
<li><b>The inflow is flat at about {k(routine)} a month and almost all of it is people finishing a tool.</b> It is flat because the traffic is: Google clicks to the personality test fell from {n(clicks[peak_month])} in {mon(peak_month)} {peak_month[:4]} to {n(clicks[low_month])} in {mon(low_month)} {low_month[:4]} and are back to a pace of only {n(round(upt_30d, -2))}. The email gate is not the limit ({pct(gate_low, 0)} or more of the people who reach it submit).</li>
<li><b>People leave fastest when they are new.</b> An organic subscriber leaves at {organic_cells[0]["rate_30d"]:.0f} per 100 per month in the first two weeks and at {organic_cells[-1]["rate_30d"]:.0f} per 100 after eight months. The list took in {n(round(summer, -3))} people in August to October, they are in that early phase now, and the study's sign-ups alone are {pct(study_share, 0)} of all current exits. That is the main reason exits doubled.</li>
<li><b>Every email has a price.</b> Since August each 1,000 emails delivered cost {min(r["per_1000_emails"] for r in load[-4:]):.1f} to {max(r["per_1000_emails"] for r in load[-4:]):.1f} subscribers, and a whole-list email costs about {n(round(kinds["whole_list"]["unsubscribes_per_send"], -2))}. Promotions are not worse than editions.</li>
<li><b>Most sign-ups never become readers.</b> Of 100 organic sign-ups three or more months old, {yield_group["organic"]["per_100"]["reader"]:.0f} read regularly, {yield_group["organic"]["per_100"]["occasional"]:.0f} open now and then, {yield_group["organic"]["per_100"]["never_opened"]:.0f} have never opened an email and {100 - yield_group["organic"]["per_100"]["active"]:.0f} have left. They gave an email to get a report, not to get a newsletter.</li>
<li><b>What to expect.</b> With the same sending pattern and no event, December lands between about {signed(round(routine + tail_7d - sc["exits_now_30d"]["high"], -3))} and {signed(round(routine + tail_7d - sc["exits_now_30d"]["low"], -3))}. As the summer cohort settles the gap narrows to roughly {n(-round(sc["settled_net_30d"]["mid"], -2))} a month, which two or three of the fixes below would close.</li>
</ol>
</section>

<section>
<h2>1. The months</h2>
<p>beehiiv's own table shows {len(beehiiv_negative)} negative months in 2026 ({", ".join(mon(m["month"]) for m in beehiiv_negative)}). The last two columns take out what will not repeat by itself: the study's sign-ups, the Leaf batches, the January backlog upload and the Unique Traits launch days. What is left is the routine flow, and it has been below the exits in every month since {mon(negative_run[0][0])}. The early months were positive only because of ads: {n(next(m["ads"] for m in flow if m["month"] == "2026-04"))} ad sign-ups in April alone.</p>
{figure("Routine new subscribers against people who left, per month", charts.legend([("Routine new subscribers (tools, forms, ads)", S1), ("People who left", S2)]) + chart1,
        "Routine = organic sign-ups plus ads. January to March use the ad estimate of the Nov 18 report (ad tags did not exist on records before Mar 27).")}
{table(["Month", "New subscribers", "Left", "Net (beehiiv)", "Routine new subscribers", "Net without one-offs"], month_rows)}
</section>

<section>
<h2>2. Where the exits come from</h2>
<h3>Emails delivered set the level</h3>
<p>{pct(nov_load["send_unsubscribes"] / nov_load["all_unsubscribes"], 0)} of November's exits ({n(nov_load["send_unsubscribes"])} of {n(nov_load["all_unsubscribes"])}) are booked on a specific email. The rate per email has been steady inside each period: {min(spring):.1f} to {max(spring):.1f} per 1,000 delivered from March to July, {min(autumn):.1f} to {max(autumn):.1f} since August, when the list filled with newer people. In November {n(nov_load["emails"])} emails went out, {dp["emails_per_subscriber_this_month"]} per subscriber.</p>
{figure("People who left each month, by where the exit was booked", charts.legend([("Booked on a newsletter or promo email", S1), ("Outside any send", S2)]) + chart2,
        f'Exits outside any send stayed under 900 a month until April, grew from May and peaked in August ({n(next(r["outside_sends"] for r in load if r["month"] == "2026-08"))}), the month of the first study wave. The welcome sequence explains only {n(big_news["unsubscribes"] + iq["unsubscribes"] + coach["unsubscribes"])} of them in total; the rest is open (see the limits at the end).')}
{table(["Month", "Emails delivered", "Left on a send", "Per 1,000 emails", "Left in total", "Outside any send"], load_rows)}

<h3>What one email costs</h3>
<p>Since August a whole-list email has cost {n(kinds["whole_list"]["unsubscribes_per_send"])} subscribers on average ({kinds["whole_list"]["sends"]} emails) and an email to part of the list {n(kinds["segment"]["unsubscribes_per_send"])} ({kinds["segment"]["sends"]} emails). Per 1,000 recipients promotions lose {promo["promo"]["per_1000_recipients"]:.1f} and editions {promo["edition"]["per_1000_recipients"]:.1f}, so promotions are not the leak. The people who leave are mostly people who read: emails opened by 30% or more of their audience lose {bands["30%+"]["per_1000_recipients"]:.1f} per 1,000 recipients, those opened by under 10% lose {bands["under 10%"]["per_1000_recipients"]:.1f}.</p>
<p>One send isolates the least-engaged block: on {day(dormant["date"])} "{esc(dormant["subject"])}" went to {n(dormant["recipients"])} people who rarely open. {pct(dormant["open_rate"])} opened it, {n(dormant["unsubscribes"])} unsubscribed and {dormant["spam_reports"]} reported it as spam, more complaints than all but {len(more_spam)} of the {len(dp["editions_since_oct"])} emails sent since October.</p>
{table(["Date", "Email", "Recipients", "Share of list", "Opened", "Left", "Per 1,000", "Spam reports"], edition_rows, left_cols=(0, 1),
       caption="Every email to 20,000+ people since Oct 1 (US Eastern send date; split sends merged)")}

<h3>Who is leaving right now</h3>
<p>Two snapshots of the same {n(win["at_risk"])} people, taken {win["window_days"]:.0f} days apart (Nov 18 and Nov 27), show exactly who left in between: {n(win["exits"])} of them. Scaled to 30 days:</p>
{table(["Group", "Active", f'Left in {win["window_days"]:.0f} days', "Per 100 per 30 days", "Exits per 30 days"], group_rows)}
{figure("Organic subscribers: leaving rate by time since sign-up (per 100 per 30 days)", chart3,
        f'Measured on {n(sum(c["at_risk"] for c in organic_cells))} organic subscribers between Nov 18 and Nov 27. Independent recount, all groups pooled, share who left in the window, subscribed under 30 days against 120 days or more: {esc(window_check)}.')}

<h3>When they leave</h3>
<p>Of every 100 organic sign-ups three or more months old, {100 * early["ever"]:.0f} have left. {100 * early["before_any_email"]:.1f} left before beehiiv had sent them anything, {100 * early["within_1"]:.1f} within one email and {100 * early["within_3"]:.1f} within three: half of all the exits happen in the first three emails. They are not people who never looked: among those who left after receiving at least one email, {pct(1 - (exits_org["left_never_opened"] - exits_org["bins"][0]["left"]) / (exits_org["left"] - exits_org["bins"][0]["left"]), 0)} had opened one.</p>
{figure("Organic sign-ups who left, by emails received before leaving (per 100 sign-ups)", chart4,
        f'{n(exits_org["joined"])} organic sign-ups from Mar 31 to Aug 29; {n(exits_org["left"])} have left.')}
<p>The first emails a new subscriber gets from beehiiv are a sales sequence. All-time figures:</p>
{table(["Sent on", "Subject", "Delivered", "Opened", "Unsubscribed", "Rate"], auto_rows, left_cols=(0, 1))}
<p>"Big news" loses {big_news_rate / edition_rate:.1f} times as many readers as a normal edition, but the whole sequence accounts for {n(big_news["unsubscribes"] + iq["unsubscribes"] + coach["unsubscribes"])} exits since April, so it is a quality problem more than a volume one.</p>
</section>

<section>
<h2>3. What a sign-up is worth</h2>
<p>The same snapshot carries each person's lifetime opens, so each source can be judged by what its sign-ups became. Only sign-ups at least 90 days old are counted (Mar 31 to Aug 29), so everyone had time to show their habit.</p>
{figure("Of every 100 sign-ups, by source", seg_legend + seg, note_seg)}
{seg_table}
<p>By the tool that created the subscriber (organic sign-ups only):</p>
{table(["First tool", "Sign-ups", "Readers per 100", "Now and then", "Never opened", "Left"], tool_rows)}
</section>

<section>
<h2>4. Why the inflow does not grow</h2>
<p>The Ultimate Personality Test is the largest organic source, and its Google clicks decide its sign-ups: {per_click["2025-08"]:.2f} emails submitted per click in August 2025, {per_click["2026-05"]:.2f} in May, {per_click[last_month]:.2f} in November. Clicks fell from {n(clicks[peak_month])} to {n(clicks[low_month])} and are back to {n(clicks[last_month])} in the first {dp["search_days_last_month"]} days of November.</p>
{figure("Ultimate Personality Test: Google clicks and emails submitted per month (non-paid)", charts.legend([("Google clicks", S1), ("Emails submitted", S2)], line=True) + chart5, note_upt)}
<p>The tools convert well once someone starts: since May, {pct(reach_low, 0)} to {pct(reach_high, 0)} of starters reach the email step and {pct(gate_low, 0)} to {pct(min(gate_high, 1), 0)} of those submit an email. That last number is the catch. The gate (read in the Rationality test) says "Please enter your email address so we can email your customized report" and mentions "occasional updates"; almost nobody declines, and what follows is about {dp["emails_per_subscriber_this_month"]} emails a month.</p>
<p>The site's articles are the other audience, and they are not asked. Articles had {n(www["2026-05"]["www_post"][0])} readers in May, {n(www["2026-06"]["www_post"][0])} in June and {n(www["2026-11"]["www_post"][0])} in the first 26 days of November. A recent article, rendered in Chrome at desktop and phone width and scrolled to the end, has no email field: the only way to subscribe is the "Subscribe" link in the menu. Every sign-up form together brought {n(nov_buckets.get("forms", 0))} subscribers in November, against {n(nov_buckets.get("tools", 0))} from tools.</p>
</section>

<section>
<h2>5. The arithmetic</h2>
<p>Exits per 30 days are each group's size times its measured leaving rate. The inflow is the last 28 days of tool, form and ad sign-ups.</p>
{table(["Situation", "New per 30 days", "Leaving per 30 days", "Net per 30 days"], scen_rows, left_cols=(0, 1, 2))}
<p>The settled range is wide because the leaving rate of long-standing subscribers is the least certain number here: {sc["settled_rates"]["low"]:.1f} per 100 per month measured directly on people subscribed 8 months or more, and {sc["old_base_rate_30d"]["low"]:.1f} to {sc["old_base_rate_30d"]["high"]:.1f} for the pre-2026 base, which can only be estimated by subtraction over a nine-day window. Either way the settled gap is a few thousand a month at most, which is the size of what the fixes below are worth.</p>
</section>

<section>
<h2>6. What would fix it, ranked</h2>
<p>Score: 10 = definitely do it, 1 = definitely do not. Each one names the measurement it rests on and what is still an assumption.</p>
{"".join(fix_card(i + 1, f) for i, f in enumerate(fixes))}
</section>

<section>
<h2>7. How this was measured, and its limits</h2>
<ul class="method">
<li><b>Subscribers.</b> Every beehiiv subscription created in 2026 ({n(dp["records"])} records) was read on Nov 27 with its status and lifetime opens, and compared with the Nov 18 snapshot of the same people. No email address or name was stored. The walk reproduces beehiiv's own "subscribed" count for every month to within 2 records.</li>
<li><b>Sources.</b> Where a subscriber came from uses the rules of the Nov 18 report unchanged (first tool and first UTM medium on the record). Ad sign-ups before Mar 27 cannot be seen on the record, so source comparisons use records from Mar 31 on.</li>
<li><b>Checks.</b> {passed} of {len(checks)} independent recounts agree with the analysis, and its unit tests pass, including synthetic lists built with no tenure effect and with a five-fold one.</li>
<li><b>The leaving rates come from one nine-day window</b> with one whole-list email, one One Helpful Idea and one promotion in it. Scaled to 30 days it gives {k(sc["exits_now_30d"]["mid"])} exits against November's actual pace of {k(sc["november_pace_30d"]["unsubscribed"])}, so it reads slightly low.</li>
<li><b>The least-engaged block's cost rests on a single send</b> (Oct 29). The saving in fix 1 should be re-measured after two or three whole-list emails without it.</li>
<li><b>Two things are unexplained.</b> {100 * early["before_any_email"]:.1f} of every 100 organic sign-ups are inactive within a day of signing up, before beehiiv has sent them anything. Two routes are possible and neither was verified: the unsubscribe link in the report email that the tool itself sends (not a beehiiv email), or people who unsubscribed in the past being switched off again when a tool re-adds them. And about {n(round(nov_load["outside_sends"], -2))} exits a month are booked on no send at all, which that first group only partly explains.</li>
<li><b>Not checked:</b> whether Gmail delivers to the inbox (no access to Postmaster data), the blog's real sign-up conversion (there is no form to measure), and what a reader is worth in revenue.</li>
</ul>
</section>
"""]
    return PAGE.replace("{{BODY}}", "".join(html_parts))


PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Net subscriber growth diagnosis</title>
<style>
:root {
  color-scheme: light;
  --page: #f9f9f9; --surface-1: #ffffff; --text-primary: #191919; --text-secondary: #666666;
  --hairline: #e7e7e7; --axis: #c2c2c2; --neg: #b3261e; --accent: #1b64be;
  --series-1: #257de0; --series-2: #f47230;
  --ramp-1: #1757ac; --ramp-2: #257de0; --ramp-3: #519ced; --ramp-4: #84b9f3;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    color-scheme: dark;
    --page: #0b0b0b; --surface-1: #191919; --text-primary: #efefef; --text-secondary: #9c9c9c;
    --hairline: #303030; --axis: #474747; --neg: #eb6263; --accent: #6aabf1;
    --series-1: #338ced; --series-2: #e76624;
  }
}
:root[data-theme="dark"] {
  color-scheme: dark;
  --page: #0b0b0b; --surface-1: #191919; --text-primary: #efefef; --text-secondary: #9c9c9c;
  --hairline: #303030; --axis: #474747; --neg: #eb6263; --accent: #6aabf1;
  --series-1: #338ced; --series-2: #e76624;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--page); color: var(--text-primary);
  font: 16px/1.55 system-ui, -apple-system, "Segoe UI", sans-serif; }
main { max-width: 860px; margin: 0 auto; padding: 40px 16px 80px; }
header { margin-bottom: 28px; }
.eyebrow { margin: 0 0 6px; font-size: 13px; letter-spacing: .06em; text-transform: uppercase; color: var(--text-secondary); }
h1 { font-size: 30px; line-height: 1.2; margin: 0 0 8px; text-wrap: balance; }
.sub { margin: 0; color: var(--text-secondary); font-size: 14px; }
section { background: var(--surface-1); border-radius: 12px; padding: 26px 28px; margin: 18px 0; }
h2 { font-size: 21px; margin: 0 0 12px; }
h3 { font-size: 16.5px; margin: 28px 0 8px; }
p { margin: 0 0 12px; }
small { color: var(--text-secondary); font-size: 12.5px; }
.lead { font-size: 17.5px; }
.tiles { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 18px 0 20px; }
.tile { border: 1px solid var(--hairline); border-radius: 10px; padding: 12px 14px; }
.tile-label { font-size: 13px; color: var(--text-secondary); }
.tile-value { font-size: 28px; font-weight: 600; line-height: 1.25; }
.tile-note { font-size: 12.5px; color: var(--text-secondary); line-height: 1.4; }
.findings { padding-left: 20px; margin: 0; }
.findings li { margin-bottom: 10px; }
figure { margin: 18px 0 14px; }
figcaption { font-weight: 600; font-size: 14.5px; margin-bottom: 6px; }
.fig-note { font-size: 13px; color: var(--text-secondary); margin: 6px 0 0; }
.chart { width: 100%; height: auto; display: block; overflow: visible; }
.chart text { font-family: inherit; fill: var(--text-secondary); font-size: 11.5px; }
.chart .tick, .chart .cap { font-variant-numeric: tabular-nums; }
.chart .cap, .chart .endval { fill: var(--text-primary); font-size: 12px; font-weight: 600; }
.chart .endname { font-size: 11.5px; }
.chart .xsub { font-size: 10.5px; }
.chart .axis { stroke: var(--axis); stroke-width: 1; }
.chart .leader { stroke: var(--axis); stroke-width: 1; }
.chart .ring { stroke: var(--surface-1); stroke-width: 2; }
.chart .hit { fill: transparent; }
.chart .hit:hover, .chart .hit:focus { fill: var(--text-primary); fill-opacity: .05; outline: none; }
.mark { cursor: default; outline: none; }
.mark:hover, .mark:focus { filter: brightness(1.12); }
.legend { display: flex; flex-wrap: wrap; gap: 6px 18px; font-size: 13px; color: var(--text-secondary); margin: 2px 0 8px; }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.key { width: 11px; height: 11px; border-radius: 2px; display: inline-block; }
.key.line { width: 16px; height: 2px; border-radius: 1px; }
.seg-row { display: grid; grid-template-columns: 170px 1fr; align-items: center; gap: 12px; margin: 8px 0; }
.seg-label { font-size: 14px; line-height: 1.25; }
.seg-label small { display: block; }
.seg-bar { display: flex; gap: 2px; height: 28px; }
.seg-bar span { border-radius: 4px; font-size: 12.5px; font-weight: 600; display: flex; align-items: center;
  padding-left: 7px; min-width: 0; white-space: nowrap; overflow: visible; }
.table-wrap { overflow-x: auto; margin: 10px 0 14px; }
table { border-collapse: collapse; width: 100%; font-size: 13.5px; }
caption { text-align: left; font-size: 13px; color: var(--text-secondary); padding-bottom: 6px; }
th { font-weight: 600; color: var(--text-secondary); font-size: 12.5px; border-bottom: 1px solid var(--axis); padding: 6px 8px; vertical-align: bottom; }
td { border-bottom: 1px solid var(--hairline); padding: 6px 8px; vertical-align: top; }
.r { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.l { text-align: left; }
.neg { color: var(--neg); }
.fix { border-top: 1px solid var(--hairline); padding: 18px 0 6px; }
.fix-head { display: flex; align-items: center; gap: 12px; margin-bottom: 8px; }
.fix h3 { margin: 0; font-size: 17.5px; }
.score { flex: none; min-width: 52px; text-align: center; font-weight: 700; font-size: 19px; color: var(--accent);
  border: 1.5px solid var(--accent); border-radius: 8px; padding: 3px 6px; }
.score small { color: var(--accent); font-weight: 500; font-size: 11.5px; }
.fix p { font-size: 15px; margin-bottom: 9px; }
.lay { color: var(--text-secondary); }
.method { padding-left: 20px; margin: 0; font-size: 14.5px; }
.method li { margin-bottom: 8px; }
.tip { position: fixed; z-index: 10; pointer-events: none; background: var(--text-primary); color: var(--surface-1);
  border-radius: 6px; padding: 6px 9px; font-size: 12.5px; line-height: 1.4; max-width: 260px; display: none; }
.tip b { display: block; font-size: 13.5px; }
@media (max-width: 640px) {
  section { padding: 20px 16px; }
  h1 { font-size: 24px; }
  .tiles { grid-template-columns: repeat(2, 1fr); }
  .seg-row { grid-template-columns: 1fr; gap: 4px; }
}
</style>
</head>
<body>
<main>
{{BODY}}
</main>
<div class="tip" id="tip" role="tooltip"></div>
<script>
(function () {
  var tip = document.getElementById('tip');
  function show(el, x, y) {
    var parts = el.getAttribute('data-tip').split('|');
    tip.textContent = '';
    var head = document.createElement('span'); head.textContent = parts[0]; tip.appendChild(head);
    parts.slice(1).forEach(function (p) { var b = document.createElement('b'); b.textContent = p; tip.appendChild(b); });
    tip.style.display = 'block';
    var w = tip.offsetWidth, h = tip.offsetHeight;
    tip.style.left = Math.max(8, Math.min(x + 14, window.innerWidth - w - 8)) + 'px';
    tip.style.top = Math.max(8, y - h - 12) + 'px';
  }
  function hide() { tip.style.display = 'none'; }
  document.querySelectorAll('[data-tip]').forEach(function (el) {
    el.addEventListener('pointermove', function (e) { show(el, e.clientX, e.clientY); });
    el.addEventListener('pointerleave', hide);
    el.addEventListener('focus', function () { var r = el.getBoundingClientRect(); show(el, r.left + r.width / 2, r.top); });
    el.addEventListener('blur', hide);
  });
})();
</script>
</body>
</html>
"""


def main():
    dp = json.loads((HERE / "datapoints.json").read_text())
    checks = json.loads((HERE / "cross_check_results.json").read_text())
    OUT.write_text(build(dp, checks))
    print(f"-> {OUT}")
    if "--no-open" not in sys.argv:
        subprocess.run(["open", "-a", "Google Chrome", str(OUT)], check=False)


if __name__ == "__main__":
    main()
