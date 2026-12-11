"""Shared Markdown -> standalone HTML page for the reports/*_src builders.

One source for the page shell, the base CSS and the subtitle timestamp format, so each report's builder only
supplies its Markdown, its title and any extra CSS.

Also the one home of the scored-ideas format (Igor's rule for recommendations): numbered `### N. Name` blocks, each
holding exactly one `**Score: X/10.**` line. `with_badges` puts a score badge and an anchor on every such heading and
an at-a-glance table before the first one; render the result with `IDEAS_CSS` and `IDEAS_EXTENSIONS`.
"""
import re
from datetime import datetime

import markdown

BASE_CSS = """
body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif;max-width:760px;margin:40px auto;padding:0 20px;color:#222;line-height:1.55;font-size:17px}
h1{font-size:30px;line-height:1.2;margin-bottom:6px}
h1+p{color:#666;font-size:15px;margin-top:0}
h2{font-size:24px;margin-top:48px;border-top:1px solid #e5e5e5;padding-top:24px}
h3{font-size:19px;margin-top:28px}
li{margin:6px 0}
ol li{padding-left:4px}
a{color:#1a5fb4;word-break:break-all}
strong{color:#111}
"""


def timestamp(now=None):
    """Report subtitle timestamp, yyyy-mm-dd hh:mm[am/pm] (e.g. 2026-11-06 03:05pm)."""
    now = now or datetime.now()
    return now.strftime("%Y-%m-%d %I:%M") + now.strftime("%p").lower()


def render_page(md_text, title, extra_css="", extensions=("sane_lists", "toc"), subtitle=None):
    """Return a complete HTML document for md_text. `subtitle` (plain text) is placed right under the first h1."""
    body = markdown.markdown(md_text, extensions=list(extensions))
    if subtitle:
        head, sep, tail = body.partition("</h1>")
        if not sep:
            raise ValueError("subtitle needs a level-1 heading to sit under")
        body = f"{head}{sep}\n<p>{subtitle}</p>{tail}"
    return ("<!doctype html><html><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{title}</title><style>{BASE_CSS}{extra_css}</style></head><body>{body}</body></html>")


# --- Scored ideas ---------------------------------------------------------------------------------------------------

REC_HEADING = re.compile(r"^### (\d+)\. (.+)$", re.M)
ANY_HEADING = re.compile(r"^#{1,6} ", re.M)
SCORE = re.compile(r"\*\*Score: (\d+)/10\.\*\*")
IDEAS_EXTENSIONS = ("tables", "sane_lists", "toc", "attr_list", "md_in_html")

IDEAS_CSS = """
body{max-width:920px}
a{word-break:normal;overflow-wrap:anywhere}
table{border-collapse:collapse;width:100%;font-size:14px;line-height:1.45;margin:18px 0}
th{text-align:left;font-weight:600;color:#555;border-bottom:2px solid #ddd;padding:8px 10px}
td{vertical-align:top;border-bottom:1px solid #eee;padding:9px 10px}
code{font-size:.88em;background:#f5f5f5;padding:1px 4px;border-radius:3px}
.score{display:inline-block;font-size:13px;font-weight:700;padding:2px 9px;border-radius:11px;margin-right:6px;vertical-align:middle;white-space:nowrap}
.score.hi{background:#e3f3e8;color:#1c6b36}
.score.mid{background:#fcf1d2;color:#7a5a00}
.score.lo{background:#eeeeee;color:#666}
"""


def band(score):
    """Badge colour band: 7+ strong, 5-6 worthwhile, 4 or less not recommended."""
    return "hi" if score >= 7 else "mid" if score >= 5 else "lo"


def verdict(score):
    """Ideas scored 5 or more are adopted, the rest are left alone."""
    return "Adopt" if score >= 5 else "Leave alone"


def recommendations(md):
    """[(number, name, score)] in document order. Each '### N. Name' block must hold exactly one 'Score: X/10.'"""
    out = []
    for h in REC_HEADING.finditer(md):
        nxt = ANY_HEADING.search(md, h.end())
        block = md[h.end():nxt.start() if nxt else len(md)]
        scores = SCORE.findall(block)
        if len(scores) != 1:
            raise ValueError(f"recommendation {h.group(1)} has {len(scores)} score lines, expected 1")
        out.append((int(h.group(1)), h.group(2).strip(), int(scores[0])))
    return out


def badge(score):
    return f'<span class="score {band(score)}">{score}/10</span>'


def glance_table(recs):
    """Markdown table linking to each recommendation (anchors rec-N are set by with_badges)."""
    rows = ["| Score | Recommendation | Verdict |", "|---|---|---|"]
    rows += [f"| {badge(s)} | [{n}. {name}](#rec-{n}) | {verdict(s)} |" for n, name, s in recs]
    return "\n".join(rows)


def with_badges(md):
    """Put the score badge and a stable anchor on every recommendation heading, and the glance table before the first."""
    recs = recommendations(md)
    by_number = {n: s for n, _, s in recs}

    def heading(m):
        n = int(m.group(1))
        return f"### {badge(by_number[n])} {n}. {m.group(2).strip()} {{: #rec-{n} }}"

    first = REC_HEADING.search(md)
    if not first:
        raise ValueError("no recommendation headings found")
    head, tail = md[:first.start()], md[first.start():]
    return f"{head}{glance_table(recs)}\n\n{REC_HEADING.sub(heading, tail)}"
