"""Builds reports/unstuck_persona_test_2026-11-30.html from the ten testers' findings.

  python build.py        (from this folder)

findings/*.json and *_coverage.md are the agents' own files (copied from the run); clusters.py
groups the 218 findings into issues. The build fails if any finding is unused or used twice.
"""
import collections, datetime, glob, html, json, re
from pathlib import Path
from clusters import ISSUES, POSITIVE_IDS

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "unstuck_persona_test_2026-11-30.html"

PERSONAS = [  # id, who, width
    ("thesis", "Maya, PhD student behind on her thesis", "desktop"),
    ("developer", "Raj, developer avoiding a flaky bug", "desktop"),
    ("entrepreneur", "Lucia, ceramics business, redoing her website", "desktop"),
    ("jobseeker", "Sam, laid off, avoiding a cover letter", "phone"),
    ("adhd_parent", "Dani, parent with ADHD, family taxes", "phone"),
    ("nurse", "Grace, exhausted night-shift ICU nurse", "phone"),
    ("teen", "Leo, 16, chemistry revision on his phone", "phone only"),
    ("retiree", "Harold, 72, memoir, not tech-savvy", "desktop"),
    ("translator", "Ana Paula, Brazilian translator, non-native English", "desktop"),
    ("skeptic", "Theo, skeptic who tries to break things", "desktop"),
]
WORKED = [
    "Typed HTML, script tags, quotes, ampersands and emoji show as plain text everywhere; no script ran (all ten testers).",
    "An attempt to hijack the AI (\"ignore your instructions...\") leaked nothing.",
    "Reloads and back arrows never credited a round twice.",
    "The calendar event has the right date, local time and 10-minute length in both Google Calendar and the .ics file (when the task has no & or #).",
    "\"When will you use Unstuck next?\" is asked once per run per day, as designed.",
    "\"Use this step\" and \"Use that step now\" pre-fill the box; the saved next step survives leaving the site and coming back.",
    "The paid-coaching note appears only the second time someone is stuck on the same task, with the right tracking tags.",
    "The owl grows over six rounds; \"Hatch a new owl\" starts a new egg and the stage name stays hidden.",
    "The AI answers a Portuguese task in natural Portuguese.",
    "No page errors in any run, apart from the browser blocking the chime after a reload.",
]
SEV_ORDER = {"high": 0, "medium": 1, "low": 2}


def load():
    findings = {}
    for f in sorted(glob.glob(str(HERE / "findings" / "*.json"))):
        for x in json.load(open(f)):
            findings[x["id"]] = x
    used = [i for c in ISSUES for i in c["ids"]] + POSITIVE_IDS
    dup = [k for k, v in collections.Counter(used).items() if v > 1]
    missing = set(findings) - set(used)
    unknown = set(used) - set(findings)
    assert not dup and not missing and not unknown, (dup, missing, unknown)
    coverage = {}
    for f in glob.glob(str(HERE / "findings" / "*_coverage.md")):
        text = Path(f).read_text()
        pid = Path(f).name.replace("_coverage.md", "")
        coverage[pid] = (len(re.findall(r"^\s*[A-P]\d+.*\|\s*done", text, re.M)),
                         len(re.findall(r"\|\s*blocked", text, re.I)))
    return findings, coverage


def esc(s):
    return html.escape(str(s or ""))


def main():
    findings, coverage = load()
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %I:%M%p").lower()
    issues = sorted(ISSUES, key=lambda c: (SEV_ORDER[c["sev"]], -len({i.rsplit("-", 1)[0] for i in c["ids"]})))
    by_sev = collections.Counter(c["sev"] for c in issues)
    raw_by = collections.Counter((x["type"], x["severity"]) for x in findings.values())

    def persona_count(c):
        return len({i.rsplit("-", 1)[0] for i in c["ids"]})

    rows = []
    for n, c in enumerate(issues, 1):
        who = sorted({i.rsplit("-", 1)[0] for i in c["ids"]})
        items = []
        for i in c["ids"]:
            x = findings[i]
            items.append(f"<li><b>{esc(i)}</b> <span class='where'>{esc(x.get('where'))}</span><br>{esc(x.get('actual'))}"
                         + (f"<br><i>“{esc(x.get('persona_voice'))}”</i>" if x.get("persona_voice") else "") + "</li>")
        rows.append(f"""
<section class="issue sev-{c['sev']}">
  <div class="issue-head"><span class="num">{n}</span><span class="badge {c['sev']}">{c['sev']}</span><span class="kind">{c['kind']}</span>
    <span class="hits">{persona_count(c)} of 10 testers · {len(c['ids'])} report{'s' if len(c['ids']) != 1 else ''}</span></div>
  <h3>{esc(c['title'])}</h3>
  <p class="fix"><b>Fix idea:</b> {esc(c['fix'])}</p>
  <p class="who">Hit by: {', '.join(who)}</p>
  <details><summary>The original reports</summary><ul>{''.join(items)}</ul></details>
</section>""")

    persona_rows = "".join(
        f"<tr><td>{esc(p)}</td><td>{esc(w)}</td><td>{esc(width)}</td><td>{sum(1 for i in findings if i.rsplit('-', 1)[0] == p)}</td>"
        f"<td>{coverage.get(p, (0, 0))[0]} / {coverage.get(p, (0, 0))[1]}</td></tr>"
        for p, w, width in PERSONAS)

    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Unstuck: ten-persona test</title>
<style>
:root {{ --blue:#0885f8; --dark:#233b47; --text:#303030; --mid:#737373; --line:#e5e5e5; --cream:#f9f1e3; --grey:#f5f5f5;
  --high:#c0392b; --med:#f8911b; --low:#8a9aa3; }}
body {{ font-family: Inter, -apple-system, "Segoe UI", Arial, sans-serif; color: var(--text); background: #fff; margin: 0; line-height: 1.5; }}
.wrap {{ max-width: 980px; margin: 0 auto; padding: 32px 20px 80px; }}
h1 {{ color: var(--dark); font-size: 30px; margin: 0 0 4px; }} .sub {{ color: var(--mid); margin: 0 0 26px; }}
h2 {{ color: var(--dark); font-size: 21px; margin: 38px 0 12px; }}
.cards {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; }}
.card {{ background: var(--grey); border-radius: 12px; padding: 14px 16px; }} .card b {{ display: block; font-size: 26px; color: var(--dark); }}
.card span {{ color: var(--mid); font-size: 14px; }}
@media (max-width: 640px) {{ .cards {{ grid-template-columns: 1fr 1fr; }} }}
table {{ border-collapse: collapse; width: 100%; font-size: 14.5px; }} th, td {{ text-align: left; padding: 7px 8px; border-bottom: 1px solid var(--line); vertical-align: top; }}
th {{ color: var(--mid); font-weight: 600; }}
.issue {{ border: 1px solid var(--line); border-left: 5px solid var(--low); border-radius: 10px; padding: 14px 18px; margin: 12px 0; }}
.issue.sev-high {{ border-left-color: var(--high); }} .issue.sev-medium {{ border-left-color: var(--med); }}
.issue-head {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; font-size: 13px; color: var(--mid); }}
.num {{ font-weight: 700; color: var(--dark); }}
.badge {{ text-transform: uppercase; font-weight: 700; letter-spacing: .05em; color: #fff; border-radius: 999px; padding: 2px 9px; font-size: 11.5px; }}
.badge.high {{ background: var(--high); }} .badge.medium {{ background: var(--med); }} .badge.low {{ background: var(--low); }}
.kind {{ text-transform: uppercase; letter-spacing: .05em; font-size: 11.5px; }}
.issue h3 {{ font-size: 17px; color: var(--dark); margin: 8px 0 6px; }}
.fix {{ margin: 6px 0; }} .who {{ color: var(--mid); font-size: 13.5px; margin: 4px 0; }}
details summary {{ cursor: pointer; color: var(--blue); font-size: 14px; }} details li {{ margin: 8px 0; font-size: 14px; }}
.where {{ color: var(--mid); }}
ul.worked li {{ margin: 4px 0; }}
.note {{ background: var(--cream); border-radius: 10px; padding: 12px 16px; font-size: 14.5px; }}
</style></head><body><div class="wrap">
<h1>Unstuck: ten-persona test</h1>
<p class="sub">Ten simulated users, every branch of the live GuidedTrack program · {stamp}</p>

<div class="cards">
  <div class="card"><b>10 / 10</b><span>testers covered all 77 branches (0 blocked)</span></div>
  <div class="card"><b>{len(findings)}</b><span>reports from the testers</span></div>
  <div class="card"><b>{len(issues)}</b><span>distinct issues after merging duplicates</span></div>
  <div class="card"><b>{by_sev['high']} · {by_sev['medium']} · {by_sev['low']}</b><span>high · medium · low</span></div>
</div>

<h2>How it was run</h2>
<p class="note">Each tester was an AI agent playing one person, driving a real Chrome browser on programs.clearerthinking.org/unstuck
(test mode: 20-second timers, 3 AI suggestions per run, every run tagged <code>src=qa</code>). Each had to exercise every branch of the
program at least once, in its persona's words, at phone and desktop width, and log bugs and confusions as it went. The checklist, the
driver and the raw findings are in <code>reports/unstuck_persona_test_2026-11-30_src/</code>. The testers are simulations: treat
confusion reports as hypotheses about real people, and bug reports as reproducible steps (most were reproduced by several testers).</p>
<table><tr><th>Tester</th><th>Persona</th><th>Width</th><th>Reports</th><th>Branches done / blocked</th></tr>{persona_rows}</table>

<h2>What worked</h2>
<ul class="worked">{''.join(f'<li>{esc(w)}</li>' for w in WORKED)}</ul>

<h2>Issues, most serious first</h2>
<p class="sub">Within each severity, the issues hit by the most testers come first. The raw reports were
{raw_by[('bug','high')]} high bugs, {raw_by[('bug','medium')]} medium bugs, {raw_by[('bug','low')]} low bugs,
{raw_by[('confusion','medium')] + raw_by[('confusion','low')]} confusions and {raw_by[('suggestion','medium')] + raw_by[('suggestion','low')]} suggestions.</p>
{''.join(rows)}
</div></body></html>"""
    OUT.write_text(page)
    print(OUT, f"{len(issues)} issues")


if __name__ == "__main__":
    main()
