"""The tip jar inside live blog posts: which posts carry it, where it sits in each, how it gets there.

The tip jar is one HTML block, wix/tip_jar_web.html. In a Wix blog post it lives in an "HTML code" embed, and
every placement has its own Stripe client_reference_id (REF in the block's script), so tips can be counted per
post. wix/tip_jar_placements.json is the list of placements: the post, the block of the article the tip jar
follows, and why there. This script works from that list.

    python tip_jar_placements.py --rank                    # the most viewed articles: GA4 views per month over
                                                           # the last 12 months, without the tool pages listed
                                                           # under not_articles in the placements file
    python tip_jar_placements.py --outline <slug>          # a post's blocks, numbered, to choose the place
    python tip_jar_placements.py --check                   # every placement against the live posts; changes nothing
    python tip_jar_placements.py --apply [--only <slug>]   # insert the tip jar and publish the post
    python tip_jar_placements.py --remove [--only <slug>]  # take it out again and publish the post

Safety, all of it checked live right before a post is touched:
- a post whose draft differs from the live post is never published from here (that would push a teammate's
  pending edit live). Title, summary, cover, categories, tags, related posts, SEO and content are compared.
  One difference does not count: the frame height of an embed, which the Wix editor measures again and saves
  whenever somebody opens a post (how "Should you steelman" got its "unpublished changes" on 2026-11-19);
- a post that already carries a tip jar is left alone;
- the article itself is never edited: after the write, the post minus the added blocks must equal the post
  before, block for block, or the old content is put back and the run stops;
- the content before each change is saved in wix/data/tip_jar_backups/ (not in git).

Publishing a post's content moves its public "Updated" date to today (CLAUDE.md, the related_posts entry).
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "wix" / "tip_jar_web.html"
PLACEMENTS = ROOT / "wix" / "tip_jar_placements.json"
BACKUPS = ROOT / "wix" / "data" / "tip_jar_backups"
SITE = "https://www.clearerthinking.org"

# The embed's frame on desktop (on phones Wix fits the height to the content). The card is 501 px tall in the
# 740 px article column; 525 leaves room for one more wrapped line. The post of 2026-12-24 shows 501 because
# the Wix editor re-measures an embed when somebody opens the post in it.
EMBED_WIDTH, EMBED_HEIGHT = "940", "525"
REF_LINE = re.compile(r"var REF = '([^']*)';")
REF_OK = re.compile(r"[A-Za-z0-9_-]{1,200}")  # what Stripe keeps as a client_reference_id
MARK = 'class="tj-card"'  # tells a tip jar from the other HTML embeds of a post (sponsor box, rating box)
EMPTY_PARAGRAPH = {"type": "PARAGRAPH", "nodes": [], "paragraphData": {"textStyle": {"textAlignment": "AUTO"}}}


class PlacementError(Exception):
    """A placement that cannot be made safely. The message says why."""


# --- the block -----------------------------------------------------------------------------------------------
def ref_for(slug: str, copy_version: int = 1) -> str:
    """The Stripe reference of the tip jar in one post: tipjar_web_<slug>_v<copy version>."""
    clean = re.sub(r"[^A-Za-z0-9_-]+", "-", slug).strip("-")
    ref = f"tipjar_web_{clean}_v{copy_version}"
    if not clean or not REF_OK.fullmatch(ref):
        raise PlacementError(f"no valid Stripe reference can be made from the slug {slug!r}")
    return ref


def embed_html(source: str, ref: str) -> str:
    """The block as it goes into a post: the source without its HTML comments, carrying this placement's REF."""
    if not REF_OK.fullmatch(ref):
        raise PlacementError(f"{ref!r} is not a valid Stripe reference")
    if len(REF_LINE.findall(source)) != 1:
        raise PlacementError("the source must hold exactly one \"var REF = '...';\" line")
    html = re.sub(r"<!--[\s\S]*?-->\n?", "", source)
    return REF_LINE.sub(lambda _: f"var REF = '{ref}';", html)


def tip_jar_ref(node: dict) -> str | None:
    """The REF of a tip jar embed, or None when the node is anything else."""
    html = (node.get("htmlData") or {}).get("html", "") if node.get("type") == "HTML" else ""
    found = REF_LINE.search(html)
    return found.group(1) if found and MARK in html else None


def tip_jars(rich: dict) -> list[str]:
    return [ref for ref in map(tip_jar_ref, rich.get("nodes", [])) if ref]


# --- the article ---------------------------------------------------------------------------------------------
def text_of(node) -> str:
    """All the text inside a node, in reading order."""
    out: list[str] = []

    def walk(n):
        if isinstance(n, dict):
            if "textData" in n:
                out.append(n["textData"].get("text", ""))
            for child in n.get("nodes", []):
                walk(child)
        elif isinstance(n, list):
            for child in n:
                walk(child)

    walk(node)
    return "".join(out)


def label_of(node: dict) -> str:
    """What identifies a block to a person: its text, or for a button what the button says."""
    text = re.sub(r"\s+", " ", text_of(node)).strip()
    return text or ((node.get("buttonData") or {}).get("text") or "").strip()


def is_spacer(node: dict) -> bool:
    return node.get("type") == "PARAGRAPH" and not text_of(node).strip()


def _ids(rich: dict) -> set[str]:
    found: set[str] = set()

    def walk(n):
        if isinstance(n, dict):
            if n.get("id"):
                found.add(n["id"])
            for child in n.get("nodes", []):
                walk(child)

    for node in rich.get("nodes", []):
        walk(node)
    return found


def place(rich: dict, after: dict, html: str) -> tuple[dict, list[str]]:
    """A copy of the document with the tip jar right after one top-level block, with an empty paragraph on
    each side of it (the way these posts space their embeds). Returns it and the ids it added.

    `after` names the block: {"id", "type", "text"}, where text is how its label begins ("" for a block that
    has none, such as an image without a caption). Type and text guard against a placement written for
    another version of the article. A block inside a list or a table cannot be named, so neither is ever split.
    """
    ref = REF_LINE.search(html)
    if not ref or MARK not in html:
        raise PlacementError("the block to insert is not a tip jar")
    if tip_jars(rich):
        raise PlacementError("the post already carries a tip jar")
    nodes = rich.get("nodes", [])
    at = [i for i, n in enumerate(nodes) if n.get("id") == after["id"]]
    if len(at) != 1:
        raise PlacementError(f"block {after['id']!r} is not a top-level block of the post")
    i = at[0]
    label, expected = label_of(nodes[i]), after["text"].strip()
    if nodes[i].get("type") != after["type"] or not label.startswith(expected) or (label and not expected):
        raise PlacementError(f"block {after['id']!r} is no longer the {after['type']} that begins {expected!r}")
    if i + 1 < len(nodes) and is_spacer(nodes[i + 1]):  # the article's own blank line stays above the tip jar
        i += 1
    taken = _ids(rich)
    stem = "tj" + hashlib.sha1(ref.group(1).encode()).hexdigest()[:8]

    def new_id(suffix: str) -> str:
        candidate = stem + suffix
        if candidate in taken:
            raise PlacementError(f"the post already has a block with the id {candidate}")
        taken.add(candidate)
        return candidate

    jar = {"type": "HTML", "id": new_id(""), "nodes": [], "htmlData": {
        "containerData": {"width": {"custom": EMBED_WIDTH}, "alignment": "CENTER", "spoiler": {},
                          "height": {"custom": EMBED_HEIGHT}, "textWrap": True},
        "html": html, "source": "HTML"}}
    added = [jar]
    if not is_spacer(nodes[i]):
        added.insert(0, {**copy.deepcopy(EMPTY_PARAGRAPH), "id": new_id("a")})
    if i + 1 >= len(nodes) or not is_spacer(nodes[i + 1]):
        added.append({**copy.deepcopy(EMPTY_PARAGRAPH), "id": new_id("b")})
    out = copy.deepcopy(rich)
    out["nodes"][i + 1:i + 1] = added
    return out, [n["id"] for n in added]


def without(rich: dict, ids: list[str]) -> dict:
    """A copy of the document without the top-level blocks that have these ids."""
    out = copy.deepcopy(rich)
    out["nodes"] = [n for n in out.get("nodes", []) if n.get("id") not in set(ids)]
    return out


def first_difference(before: dict, after: dict) -> str | None:
    """None when two documents are the same; otherwise a short description of the first thing that differs."""
    if before == after:
        return None
    a, b = before.get("nodes", []), after.get("nodes", [])
    if len(a) != len(b):
        return f"{len(a)} blocks before, {len(b)} after"
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return f"block {i} ({x.get('type')}, id {x.get('id')}) changed"
    return "something outside the blocks changed (document style or metadata)"


def outline(rich: dict, width: int = 150) -> list[str]:
    """One line per top-level block that has something in it: position, id, how far into the article's words
    the block ENDS, kind, and how its text begins. Empty paragraphs are left out."""
    nodes = rich.get("nodes", [])
    counts = [len(text_of(n).split()) for n in nodes]
    total, seen, lines = sum(counts) or 1, 0, []
    for i, (node, words) in enumerate(zip(nodes, counts)):
        seen += words
        if is_spacer(node):
            continue
        kind = node.get("type", "?")
        if kind == "HEADING":
            kind = f"H{(node.get('headingData') or {}).get('level', '?')}"
        elif kind == "HTML":
            kind = "TIP JAR" if tip_jar_ref(node) else "HTML"
        elif kind in ("BULLETED_LIST", "ORDERED_LIST"):
            kind = f"{kind[:2]}L x{len(node.get('nodes', []))}"
        elif kind == "BUTTON":
            kind = "BUTTON " + ((node.get("buttonData") or {}).get("text") or "")
        text = re.sub(r"\s+", " ", text_of(node)).strip()
        if len(text) > width:
            text = text[:width].rstrip() + "…"
        lines.append(f"{i:>3} {node.get('id', ''):<12} {round(100 * seen / total):>3}% {kind:<10} {words:>4}w  {text}")
    return lines


# --- the list of placements ----------------------------------------------------------------------------------
def load_placements() -> dict:
    return json.loads(PLACEMENTS.read_text(encoding="utf-8"))


def save_placements(data: dict) -> None:
    PLACEMENTS.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


# --- Wix -----------------------------------------------------------------------------------------------------
def _wix():
    import wix_publish_hub as wix
    return wix


def fetch(slug: str) -> tuple[dict, dict]:
    """The live post and its draft, both with their content."""
    wix = _wix()
    post = wix._call("GET", f"/posts/slugs/{slug}?fieldsets=RICH_CONTENT&fieldsets=URL&fieldsets=SEO")["post"]
    draft = wix._call("GET", f"/draft-posts/{post['id']}?fieldsets=RICH_CONTENT")["draftPost"]
    return post, draft


# What a person can change in the post editor besides the content. Wix's own hasUnpublishedChanges flag is not
# used: it is also set by the editor's re-measured embed heights, which are nobody's edit.
COMPARED = ("title", "excerpt", "media", "categoryIds", "tagIds", "hashtags", "relatedPostIds", "featured",
            "commentingEnabled", "memberId", "language", "pricingPlanIds", "seoData")


def without_embed_heights(rich: dict) -> dict:
    out = copy.deepcopy(rich)
    for node in out.get("nodes", []):
        if node.get("type") == "HTML":
            ((node.get("htmlData") or {}).get("containerData") or {}).pop("height", None)
    return out


def pending_edit(post: dict, draft: dict) -> str | None:
    """None when publishing the draft would put nothing live that a person changed; otherwise what differs.

    A field one side leaves out equals an empty one. A live post always shows an excerpt, but unless it is a
    custom one (customExcerpt) Wix made it from the text and the draft has none: that is not a difference.
    """
    live = {**post, "excerpt": post.get("excerpt") if post.get("customExcerpt") else None}
    for field in COMPARED:
        if (live.get(field) or None) != (draft.get(field) or None):
            return f"its draft has a different {field} than the live post"
    differs = first_difference(without_embed_heights(post.get("richContent") or {}),
                               without_embed_heights(draft.get("richContent") or {}))
    return differs and f"its draft has content the live post lacks ({differs})"


def _write(slug: str, pid: str, new: dict, before: dict, added_or_removed: list[str], removing: bool) -> None:
    """PATCH the draft, check that nothing but our blocks changed (else put the old content back), publish,
    and check the live post the same way."""
    wix = _wix()
    BACKUPS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    (BACKUPS / f"{slug[:80]}_{stamp}.json").write_text(json.dumps(before), encoding="utf-8")

    def problem(document: dict) -> str | None:
        if removing:
            return first_difference(without(before, added_or_removed), document)
        if len(tip_jars(document)) != 1:
            return "the tip jar is not in the saved post"
        return first_difference(before, without(document, added_or_removed))

    wix._call("PATCH", f"/draft-posts/{pid}", {"draftPost": {"id": pid, "richContent": new}})
    saved = wix._call("GET", f"/draft-posts/{pid}?fieldsets=RICH_CONTENT")["draftPost"]["richContent"]
    wrong = problem(saved)
    if wrong:
        wix._call("PATCH", f"/draft-posts/{pid}", {"draftPost": {"id": pid, "richContent": before}})
        raise PlacementError(f"{slug}: Wix saved something else than was sent ({wrong}); the old content was put "
                             "back in the draft, which was not published. Look at the post before going on.")
    wix._call("POST", f"/draft-posts/{pid}/publish")
    for attempt in range(5):  # the published copy can take a moment to show the new content
        live = wix._call("GET", f"/posts/{pid}?fieldsets=RICH_CONTENT")["post"]["richContent"]
        wrong = problem(live)
        if not wrong:
            return
        time.sleep(2)
    raise PlacementError(f"{slug}: the published post is not what was sent ({wrong}). Look at it now.")


def live_status(post: dict, draft: dict, ref: str) -> tuple[bool, str]:
    """Whether a placement marked live is really there, and whether the post's draft would keep it.

    The Wix editor publishes the draft. A draft saved from an editor tab that was opened before the tip jar went in
    does not have it (seen on the first placement, 2026-12-24), so publishing from that tab would take it out."""
    if tip_jars(post["richContent"]) != [ref]:
        return False, "marked live, but the post has no such tip jar"
    if tip_jars(draft["richContent"]) != [ref]:
        return True, "live with its tip jar, but its draft has none: publishing this post from the Wix editor would drop it"
    return True, "live with its tip jar"


def check(data: dict, only: str | None = None) -> list[dict]:
    """Every placement tried against the live post without writing anything."""
    source, rows = SOURCE.read_text(encoding="utf-8"), []
    for p in data["placements"]:
        if only and p["slug"] != only:
            continue
        row = {"slug": p["slug"], "state": p.get("state", "planned")}
        try:
            post, draft = fetch(p["slug"])
            rich, nodes = post["richContent"], post["richContent"]["nodes"]
            if p.get("state") == "live":
                row["ok"], row["note"] = live_status(post, draft, ref_for(p["slug"], data["copy_version"]))
            else:
                new, added = place(draft["richContent"], p["after"], embed_html(source, ref_for(p["slug"], data["copy_version"])))
                at = [n["id"] for n in new["nodes"]].index(added[0])
                shown = [n for n in new["nodes"][at + len(added):] if not is_spacer(n)]
                row.update(ok=True, blocked=pending_edit(post, draft), adds=len(added),
                           follows=f"{p['after']['type']}: {label_of(next(n for n in nodes if n['id'] == p['after']['id']))[:60]}",
                           then=f"{shown[0].get('type', '')}: {label_of(shown[0])[:60]}" if shown else "(end of the article)",
                           words_before=round(100 * sum(len(text_of(n).split()) for n in new["nodes"][:at]) /
                                              max(1, sum(len(text_of(n).split()) for n in nodes))))
        except (PlacementError, RuntimeError, KeyError) as e:
            row.update(ok=False, note=str(e)[:300])
        rows.append(row)
        time.sleep(0.2)
    return rows


def due(data: dict, only: str | None = None) -> list[dict]:
    """The placements an --apply run acts on: the planned ones. A removed placement stays removed until somebody
    sets it back to "planned" by hand, and a page listed under not_articles never gets a tip jar."""
    return [p for p in data["placements"]
            if p.get("state", "planned") == "planned" and p["slug"] not in data.get("not_articles", {})
            and (not only or p["slug"] == only)]


def apply(data: dict, only: str | None = None, pause: float = 1.0) -> None:
    source = SOURCE.read_text(encoding="utf-8")
    for p in due(data, only):
        post, draft = fetch(p["slug"])
        blocked = pending_edit(post, draft)
        if blocked:
            print(f"  skipped {p['slug']}: {blocked}")
            continue
        before = draft["richContent"]
        new, added = place(before, p["after"], embed_html(source, ref_for(p["slug"], data["copy_version"])))
        _write(p["slug"], post["id"], new, before, added, removing=False)
        p.update(state="live", published=date.today().isoformat(), added_ids=added)
        save_placements(data)
        print(f"  live: {SITE}/post/{p['slug']}", flush=True)
        time.sleep(pause)


def remove(data: dict, only: str | None = None, pause: float = 1.0) -> None:
    for p in data["placements"]:
        if (only and p["slug"] != only) or p.get("state") != "live":
            continue
        post, draft = fetch(p["slug"])
        blocked = pending_edit(post, draft)
        if blocked:
            print(f"  left alone {p['slug']}: {blocked}")
            continue
        before = draft["richContent"]
        gone = [i for i in p.get("added_ids", []) if i in {n.get("id") for n in before["nodes"]}]
        new = without(before, gone)
        if tip_jars(new):
            raise PlacementError(f"{p['slug']}: a tip jar would remain after removing the blocks this script added")
        _write(p["slug"], post["id"], new, before, gone, removing=True)
        p.update(state="removed", removed=date.today().isoformat())
        save_placements(data)
        print(f"  removed from {p['slug']}", flush=True)
        time.sleep(pause)


# --- GA4 -----------------------------------------------------------------------------------------------------
def most_viewed(days: int = 365, limit: int = 20, end: date | None = None, skip=()) -> list[dict]:
    """Blog posts by views over the `days` up to `end` (yesterday by default; the GA4 property runs on US
    Eastern time), without the slugs in `skip`. A post is one lower-cased /post/... path, so the old dated
    addresses stay separate posts. Igor's definition of "most visited" (2026-12-26): the articles with the most
    visits per month over the past 12 months, tool pages left out."""
    from google.analytics.data_v1beta.types import (DateRange, Dimension, Filter, FilterExpression, Metric,
                                                    RunReportRequest)

    import ga4_client
    from local_ipv4 import force_ipv4

    force_ipv4()
    end = end or date.today() - timedelta(days=1)
    start = end - timedelta(days=days - 1)
    report = ga4_client.get_client().run_report(RunReportRequest(
        property=ga4_client.property_path(),
        date_ranges=[DateRange(start_date=start.isoformat(), end_date=end.isoformat())],
        dimensions=[Dimension(name="pagePath")],
        metrics=[Metric(name="screenPageViews"), Metric(name=ga4_client.USERS_METRIC)],
        dimension_filter=FilterExpression(filter=Filter(field_name="pagePath", string_filter=Filter.StringFilter(
            match_type=Filter.StringFilter.MatchType.BEGINS_WITH, value="/post/"))),
        limit=100000))
    return rank_rows([(r.dimension_values[0].value, int(r.metric_values[0].value), int(r.metric_values[1].value))
                      for r in report.rows], limit, days, skip)


def rank_rows(rows: list[tuple[str, int, int]], limit: int, days: int = 365, skip=()) -> list[dict]:
    """(path, views, users) rows of a window of `days` -> the `limit` most viewed posts, without the slugs in
    `skip` (the pages that are a tool, not an article). Paths that differ only in letter case or a trailing slash
    are one post; users of merged paths are added, so they can count a visitor twice. `per_month` is the views of
    an average month of the window, a month being one twelfth of 365 days: over 365 days it is views / 12."""
    totals: dict[str, list[int]] = {}
    for path, views, users in rows:
        key = path.lower().rstrip("/")
        if key == "/post" or key[len("/post/"):] in skip:
            continue
        entry = totals.setdefault(key, [0, 0])
        entry[0] += views
        entry[1] += users
    ranked = sorted(totals.items(), key=lambda kv: (-kv[1][0], kv[0]))[:limit]
    return [{"slug": path[len("/post/"):], "views": v, "users": u, "per_month": round(v * 365 / (12 * days))}
            for path, (v, u) in ranked]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rank", action="store_true")
    ap.add_argument("--days", type=int, default=365)
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--outline", metavar="SLUG")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--remove", action="store_true")
    ap.add_argument("--only", metavar="SLUG")
    args = ap.parse_args()
    try:
        if args.rank:
            data = load_placements()
            placed = {p["slug"]: p.get("state", "planned") for p in data["placements"]}
            for n, row in enumerate(most_viewed(args.days, args.limit, skip=data.get("not_articles", {})), 1):
                print(f"{n:>3} {row['per_month']:>6} a month {row['views']:>7} views {row['users']:>7} users  "
                      f"{placed.get(row['slug'], '-'):<8} {row['slug']}")
            print("left out, not articles: " + ", ".join(data.get("not_articles", {})))
        elif args.outline:
            print("\n".join(outline(fetch(args.outline)[0]["richContent"])))
        elif args.check:
            for row in check(load_placements(), args.only):
                print(json.dumps(row, ensure_ascii=False))
        elif args.apply:
            apply(load_placements(), args.only)
        elif args.remove:
            remove(load_placements(), args.only)
        else:
            ap.print_help()
    except PlacementError as e:
        sys.exit(f"stopped: {e}")
