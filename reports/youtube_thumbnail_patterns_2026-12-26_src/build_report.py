"""Render report.md to reports/youtube_thumbnail_patterns_2026-12-26.html.

Sources, all beside this file:
  sample.json    the videos looked at (per channel: the 10 newest long videos and the 6 most viewed, drawn 2026-12-26)
  coding.tsv     what was read off each thumbnail by eye (its header explains every column)
  channels.json  channel names, groups and the fixed elements of each channel's thumbnails
  report.md      every word of the report; numbers are written as <<key>> and thumbnails as [[strip: ...]]

Nothing here measures clicks: the counts are counts of design features. Thumbnails are linked from YouTube, not copied.
Run: .venv/bin/python reports/youtube_thumbnail_patterns_2026-12-26_src/build_report.py
"""
import csv
import html
import json
import re
import statistics
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent
REPORTS = SRC.parent
sys.path.insert(0, str(REPORTS))
from md_report import IDEAS_CSS, IDEAS_EXTENSIONS, render_page, timestamp, with_badges  # noqa: E402

OUT = REPORTS / "youtube_thumbnail_patterns_2026-12-26.html"
CT = "SpencerGreenberg"
WIDE = "veritasium_wide"
TITLE_ON_IMAGE = ("TEDEd", "theschooloflifetv")  # the two channels that print the whole title on the thumbnail

CSS = """
body{max-width:980px}
.strip{display:grid;grid-template-columns:repeat(4,1fr);gap:12px 10px;margin:16px 0 6px}
.strip a{display:block;text-decoration:none;color:#666;font-size:12.5px;line-height:1.35}
.strip img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:6px;display:block;margin-bottom:4px;background:#eee;outline:1px solid #e2e2e2}
.strip.small{display:flex;flex-wrap:wrap;gap:12px 10px}
.strip.small a{width:168px}
.strip.grid8{grid-template-columns:repeat(8,1fr);gap:5px;margin:8px 0 4px}
.strip.grid8 img{border-radius:3px;margin:0}
.cap{font-size:14px;color:#666;margin:0 0 24px}
table.num{font-size:13.5px;table-layout:fixed}
table.num th,table.num td{padding:8px 6px}
table.num th:first-child{width:24%}
table.num th{vertical-align:bottom;text-align:right;font-size:12.5px;line-height:1.25}
table.num td{text-align:right;white-space:nowrap}
table.num th:first-child,table.num td:first-child{text-align:left}
table.num tr.grp td{text-align:left;color:#777;font-size:12.5px;padding-top:14px;border-bottom:1px solid #ddd}
table.num tr.all td{border-top:2px solid #ddd;font-weight:600}
table.num tr.share td{color:#666}
table.num tr.ct td{background:#eef6ff;font-weight:600}
h4{font-size:15px;margin:26px 0 0;color:#444}
"""


def load():
    sample = json.loads((SRC / "sample.json").read_text())
    lines = [l for l in (SRC / "coding.tsv").read_text().splitlines() if not l.startswith("#")]
    codes = list(csv.DictReader(lines, delimiter="\t"))
    groups = json.loads((SRC / "channels.json").read_text())
    coded = {(c["channel"], c["label"]) for c in codes}
    wanted = {(ch, v["label"]) for ch, videos in sample.items() for v in videos}
    assert len(coded) == len(codes), "a thumbnail is coded twice"
    assert coded == wanted, f"coding and sample differ: {coded ^ wanted}"
    return sample, codes, groups


def tally(rows):
    """Counts of each design feature over a list of coded thumbnails."""
    words = [int(r["words"]) for r in rows]
    with_text = [w for w in words if w]
    t = {
        "n": len(rows),
        "notext": words.count(0),
        "text": len(with_text),
        "le3": sum(w <= 3 for w in with_text),
        "med_text": statistics.median(with_text) if with_text else 0,
        "max_words": max(words),
        "real": sum(r["who"] in ("F", "P") for r in rows),
        "char": sum(r["who"] == "C" for r in rows),
        "nobody": sum(r["who"] == "N" for r in rows),
        "D": sum(r["bg"] == "D" for r in rows),
        "B": sum(r["bg"] == "B" for r in rows),
        "S": sum(r["bg"] == "S" for r in rows),
    }
    for flag in ("ptr", "emph", "cmp", "hand"):
        t[flag] = sum(r[flag] == "1" for r in rows)
    t["simple"] = t["D"] + t["B"]
    assert t["real"] + t["char"] + t["nobody"] == t["n"] == t["D"] + t["B"] + t["S"]
    return t


def num(x):
    """3.0 -> '3', 6.5 -> '6.5'."""
    return f"{x:g}"


def pct(part, whole):
    return round(100 * part / whole)


def numbers(sample, codes, groups):
    """Every figure the text may quote, by key."""
    by = {}
    for c in codes:
        by.setdefault(c["channel"], []).append(c)
    ref_keys = [c["key"] for g in groups for c in g["channels"]]
    ref = [c for c in codes if c["channel"] in ref_keys]
    all_t = tally(ref)
    no_title = tally([c for c in ref if c["channel"] not in TITLE_ON_IMAGE])
    out = {"ref_n": all_t["n"], "ref_channels": len(ref_keys)}
    for k in ("notext", "text", "le3", "real", "char", "nobody", "D", "B", "S", "simple", "ptr", "emph", "cmp", "hand"):
        out[f"{k}_n"] = all_t[k]
        out[f"{k}_pct"] = pct(all_t[k], all_t["n"])
    out["med_words"] = num(all_t["med_text"])
    out["le3_of_text_pct"] = pct(all_t["le3"], all_t["text"])
    out["nt_text_n"], out["nt_le3_n"] = no_title["text"], no_title["le3"]
    out["nt_le3_pct"] = pct(no_title["le3"], no_title["text"])
    out["emph_of_text_pct"] = pct(all_t["emph"], all_t["text"])
    scenes = [c for c in ref if c["bg"] == "S"]
    out["scene_sed_rober"] = sum(c["channel"] in ("smartereveryday", "MarkRober") for c in scenes)
    for ch, rows in by.items():
        for k, v in tally(rows).items():
            out[f"c.{ch}.{k}"] = num(v) if isinstance(v, float) else v
        for part in "RT":  # the 10 newest (R) against the 6 most viewed (T)
            sub = [r for r in rows if r["label"].startswith(part)]
            if sub:
                for k, v in tally(sub).items():
                    out[f"rt.{ch}.{k}.{part}"] = num(v) if isinstance(v, float) else v
    wide_dates = sorted(v["uploaded"] for v in sample[WIDE])
    out["wide_from"], out["wide_to"] = (f"{d[:4]}-{d[4:6]}" for d in (wide_dates[0], wide_dates[-1]))
    ct_dates = sorted(v["uploaded"] for v in sample[CT] if v["set"] == "recent")
    out["ct_from"], out["ct_to"] = (f"{d[:4]}-{d[4:6]}-{d[6:]}" for d in (ct_dates[0], ct_dates[-1]))
    return out, by


def thumb(video, caption=""):
    vid = html.escape(video["id"])
    text = f"<span>{html.escape(caption)}</span>" if caption else ""
    return (f'<a href="https://www.youtube.com/watch?v={vid}" target="_blank" rel="noopener">'
            f'<img loading="lazy" src="https://i.ytimg.com/vi/{vid}/mqdefault.jpg" alt="{html.escape(caption) or "thumbnail"}">{text}</a>')


def strip_html(spec, sample, names):
    """'[[strip: veritasium:R1,R4; kurzgesagt:R3 | caption | options]]' -> a row of linked thumbnails.
    Options: small (shown 168 px wide), years (upload year under each), bare (no channel names), grid8 (8 per row)."""
    parts = [p.strip() for p in spec.split("|")]
    picks, caption = parts[0], parts[1] if len(parts) > 1 else ""
    opts = set(parts[2].split()) if len(parts) > 2 else set()
    cells = []
    for group in picks.split(";"):
        ch, labels = (s.strip() for s in group.split(":"))
        videos = {v["label"]: v for v in sample[ch]}
        for label in (labels.split(",") if labels != "*" else list(videos)):
            v = videos[label.strip()]
            bits = [] if "bare" in opts else [names[ch]]
            if "years" in opts:
                bits.append(v["uploaded"][:4])
            cells.append(thumb(v, ", ".join(bits)))
    cls = "strip" + "".join(f" {o}" for o in ("small", "grid8") if o in opts)
    cap = f'\n<p class="cap">{caption}</p>' if caption else ""
    return f'<div class="{cls}">{"".join(cells)}</div>{cap}'


COLUMNS = [("notext", "No words"), ("med_text", "Median words when there are any"), ("real", "Real person"),
           ("char", "Drawn character"), ("D", "Dark background"), ("B", "Plain bright background"),
           ("S", "Real or detailed scene"), ("ptr", "Arrow, circle or pointing"), ("emph", "One word emphasised"),
           ("cmp", "Side by side")]


def numbers_table(by, groups, n):
    def row(name, t, cls=""):
        cells = "".join(f"<td>{num(t[k]) if k == 'med_text' else t[k]}</td>" for k, _ in COLUMNS)
        return f'<tr class="{cls}"><td>{html.escape(name)}</td>{cells}</tr>'

    head = "<tr><th>Channel (16 thumbnails each)</th>" + "".join(f"<th>{label}</th>" for _, label in COLUMNS) + "</tr>"
    body, ref = [], []
    for g in groups:
        body.append(f'<tr class="grp"><td colspan="{len(COLUMNS) + 1}">{html.escape(g["group"])}</td></tr>')
        for c in g["channels"]:
            body.append(row(c["name"], tally(by[c["key"]])))
            ref += by[c["key"]]
    t = tally(ref)
    cells = "".join(f"<td>{num(t[k]) if k == 'med_text' else t[k]}</td>" for k, _ in COLUMNS)
    body.append(f'<tr class="all"><td>All {n["ref_channels"]} channels ({t["n"]} thumbnails)</td>{cells}</tr>')
    shares = "".join("<td></td>" if k == "med_text" else f"<td>{pct(t[k], t['n'])}%</td>" for k, _ in COLUMNS)
    body.append(f'<tr class="share"><td>Share of the {t["n"]}</td>{shares}</tr>')
    body.append(row("Spencer Greenberg (Clearer Thinking)", tally(by[CT]), "ct"))
    return f'<table class="num"><thead>{head}</thead><tbody>{"".join(body)}</tbody></table>'


def systems_table(groups):
    rows = "".join(f"<tr><td><strong>{html.escape(c['name'])}</strong></td><td>{html.escape(c['fixed'])}</td></tr>"
                   for g in groups for c in g["channels"])
    return f"<table><thead><tr><th>Channel</th><th>What stays the same on every thumbnail</th></tr></thead><tbody>{rows}</tbody></table>"


def all_grids(sample, groups):
    out = []
    for g in groups:
        for c in g["channels"]:
            out.append(f"<h4>{html.escape(c['name'])}</h4>")
            out.append(strip_html(f"{c['key']}:* | | bare grid8", sample, {}))
    return "\n".join(out)


def build():
    sample, codes, groups = load()
    n, by = numbers(sample, codes, groups)
    names = {c["key"]: c["name"] for g in groups for c in g["channels"]}
    names.update({CT: "Spencer Greenberg", WIDE: "Veritasium"})
    md = (SRC / "report.md").read_text()
    assert "\u2014" not in md, "em dash in report.md"
    blocks = {"table:numbers": lambda: numbers_table(by, groups, n), "table:systems": lambda: systems_table(groups),
              "allgrids": lambda: all_grids(sample, groups)}

    def block(m):
        spec = m.group(1).strip()
        if spec.startswith("strip:"):
            return strip_html(spec[len("strip:"):], sample, names)
        return blocks[spec]()

    md = re.sub(r"\[\[(.+?)\]\]", block, md)
    md = re.sub(r"<<([\w.]+)>>", lambda m: str(n[m.group(1)]), md)  # an unknown key is a KeyError, on purpose
    title = md.splitlines()[0].lstrip("# ").strip()
    subtitle = (f"{timestamp()} · {n['ref_n']} thumbnails from {n['ref_channels']} channels, read one by one, plus 16 from "
                "Spencer's channel. Thumbnails only: topics and titles were left out on purpose.")
    OUT.write_text(render_page(with_badges(md), title, IDEAS_CSS + CSS, extensions=IDEAS_EXTENSIONS, subtitle=subtitle))
    return OUT


if __name__ == "__main__":
    print(build())
