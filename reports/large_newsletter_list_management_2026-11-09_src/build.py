"""Render "reports/Large newsletter list management.md" to reports/large_newsletter_list_management_2026-11-09.html.

The Markdown is the single source for every word and number. This builder only adds presentation: the timestamp
subtitle, a score badge on each recommendation heading and an at-a-glance table built from those same headings
(the scored-ideas helpers live in reports/md_report.py, shared with later reports).
Research notes and the CT audit behind the report: research_notes/Large newsletter list management/.
"""
import sys
from pathlib import Path

REPORTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPORTS))
from md_report import (IDEAS_CSS as EXTRA_CSS, IDEAS_EXTENSIONS, badge, band, glance_table,  # noqa: E402,F401
                       recommendations, render_page, timestamp, verdict, with_badges)

SRC = REPORTS / "Large newsletter list management.md"
OUT = REPORTS / "large_newsletter_list_management_2026-11-09.html"


def build():
    md = SRC.read_text()
    title = md.splitlines()[0].lstrip("# ").strip()
    subtitle = (f"{timestamp()} · How newsletters above a million subscribers run their lists and sends, "
                "set against a read-only audit of CT's beehiiv account (2026-11-06)")
    OUT.write_text(render_page(with_badges(md), title, EXTRA_CSS, extensions=IDEAS_EXTENSIONS, subtitle=subtitle))
    return OUT


if __name__ == "__main__":
    print(build())
