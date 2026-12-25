"""Render path_walk.md to reports/unstuck_path_walk_2026-12-24.html.

    .venv/bin/python reports/unstuck_path_walk_2026-12-24_src/build.py

path_walk.md holds every word: the bugs found by walking every path of the Unstuck tool on 2026-12-24 and the
scored suggestions for clearer wording (the shared ideas format of reports/md_report.py).
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPORTS = HERE.parent
sys.path.insert(0, str(REPORTS))
from md_report import IDEAS_CSS, IDEAS_EXTENSIONS, render_page, timestamp, with_badges  # noqa: E402

SRC = HERE / "path_walk.md"
OUT = REPORTS / "unstuck_path_walk_2026-12-24.html"

# path_walk.md wraps its tables in <div class="..." markdown="1"> so each can size its own columns.
EXTRA_CSS = IDEAS_CSS + """
.bugs td:first-child{width:9%;white-space:nowrap}
.bugs td:nth-child(2){width:47%}
.sev-high{color:#b42318;font-weight:700}
.sev-med{color:#9a5b00;font-weight:700}
.sev-low{color:#666;font-weight:700}
.state{border-left:4px solid #e8590c;background:#fff4e6;padding:.2rem 1.1rem;margin:1.2rem 0;border-radius:4px}
.copy{background:#f4f7fb;border-radius:6px;padding:.1rem .9rem;margin:.6rem 0}
.notes td:first-child{width:30%}
"""


def build(now=None):
    md = with_badges(SRC.read_text())
    return render_page(md, "Unstuck: path walk, bugs and clarity", extra_css=EXTRA_CSS, extensions=IDEAS_EXTENSIONS,
                       subtitle=f"Clearer Thinking, Unstuck tool. Report made 2026-12-24 08:20pm, updated {timestamp(now)}.")


if __name__ == "__main__":
    OUT.write_text(build())
    print(OUT)
