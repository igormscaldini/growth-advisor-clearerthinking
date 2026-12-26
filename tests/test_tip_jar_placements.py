"""Tests for tip_jar_placements.py: the block that goes into a post, where it lands in an article, the guards
that refuse an unsafe placement, the check for a teammate's pending edits, and the ranking of posts.

Every expected value below was worked out by hand on a document of a few blocks.
"""
import copy
import hashlib
import re
from pathlib import Path

import pytest

import tip_jar_placements as t

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "wix" / "tip_jar_web.html").read_text(encoding="utf-8")
JAR = "<div class=\"tj-card\">tip</div><script>var REF = 'tipjar_web_x_v1';</script>"
JAR_ID = "tj" + hashlib.sha1(b"tipjar_web_x_v1").hexdigest()[:8]


def para(node_id, text=""):
    nodes = [{"type": "TEXT", "textData": {"text": text, "decorations": []}}] if text else []
    return {"type": "PARAGRAPH", "id": node_id, "nodes": nodes, "paragraphData": {}}


def heading(node_id, text, level=2):
    return {"type": "HEADING", "id": node_id, "headingData": {"level": level},
            "nodes": [{"type": "TEXT", "textData": {"text": text, "decorations": []}}]}


def doc(*nodes):
    return {"nodes": list(nodes), "documentStyle": {}}


def kinds(rich):
    return [n["id"] for n in rich["nodes"]]


# --- the block ---------------------------------------------------------------------------------------------
def test_ref_names_the_post_and_the_copy_version():
    assert t.ref_for("how-set-in-stone-is-your-personality") == "tipjar_web_how-set-in-stone-is-your-personality_v1"
    assert t.ref_for("does-astrology-work", 3) == "tipjar_web_does-astrology-work_v3"
    # An old dated address: slashes are not allowed in a Stripe reference.
    assert t.ref_for("2019/10/16/Practice-making") == "tipjar_web_2019-10-16-Practice-making_v1"


@pytest.mark.parametrize("slug", ["", "///", "a" * 200])
def test_ref_refuses_a_slug_it_cannot_use(slug):
    with pytest.raises(t.PlacementError):
        t.ref_for(slug)


def test_embed_drops_the_comment_and_sets_the_reference():
    source = "<!-- a note\nfor people -->\n<p class=\"tj-card\">x</p><script>var REF = 'old';</script>"
    assert t.embed_html(source, "new_ref") == "<p class=\"tj-card\">x</p><script>var REF = 'new_ref';</script>"


def test_embed_of_the_first_placement_is_the_block_that_is_live():
    # The tip jar published in "How set in stone is your personality?" on 2026-12-24, read back from Wix on
    # 2026-12-26: 9,190 characters with this SHA-1. The script must produce that block exactly.
    made = t.embed_html(SOURCE, t.ref_for("how-set-in-stone-is-your-personality"))
    assert len(made) == 9190
    assert hashlib.sha1(made.encode()).hexdigest() == "6458045c3a6c46a4f274e5e69b2c3bed387ac32d"


def test_embed_for_another_post_differs_only_in_the_reference():
    first = t.embed_html(SOURCE, "tipjar_web_how-set-in-stone-is-your-personality_v1")
    other = t.embed_html(SOURCE, "tipjar_web_does-astrology-work_v1")
    assert other.replace("tipjar_web_does-astrology-work_v1", "tipjar_web_how-set-in-stone-is-your-personality_v1") == first
    assert other.count("tipjar_web_does-astrology-work_v1") == 1
    assert "<!--" not in other


@pytest.mark.parametrize("source, ref", [
    ("<p class=\"tj-card\"></p>", "ok"),  # no REF line
    ("var REF = 'a'; var REF = 'b';", "ok"),  # two of them
    ("var REF = 'a';", "has spaces"),  # Stripe would drop it
    ("var REF = 'a';", ""),
])
def test_embed_refuses_a_bad_source_or_reference(source, ref):
    with pytest.raises(t.PlacementError):
        t.embed_html(source, ref)


def test_a_tip_jar_is_told_from_other_embeds():
    jar = {"type": "HTML", "id": "j", "htmlData": {"html": JAR}}
    sponsor = {"type": "HTML", "id": "s", "htmlData": {"html": "<div>sponsor</div>"}}
    assert t.tip_jar_ref(jar) == "tipjar_web_x_v1"
    assert t.tip_jar_ref(sponsor) is None
    assert t.tip_jar_ref(para("p", "var REF = 'x'; class=\"tj-card\"")) is None  # text that looks like one
    assert t.tip_jars(doc(para("a", "x"), sponsor, jar)) == ["tipjar_web_x_v1"]


# --- where it lands ----------------------------------------------------------------------------------------
def test_place_between_the_two_blank_lines_an_article_already_has():
    # The shape of the first placement: block, two blank lines, heading. Nothing but the tip jar is added.
    before = doc(para("a", "The finding."), para("s1"), para("s2"), heading("h", "Next"))
    after, added = t.place(before, {"id": "a", "type": "PARAGRAPH", "text": "The finding"}, JAR)
    assert kinds(after) == ["a", "s1", JAR_ID, "s2", "h"]
    assert added == [JAR_ID]


def test_place_adds_the_missing_blank_line_below():
    before = doc(para("a", "The finding."), para("s1"), heading("h", "Next"))
    after, added = t.place(before, {"id": "a", "type": "PARAGRAPH", "text": "The finding"}, JAR)
    assert kinds(after) == ["a", "s1", JAR_ID, JAR_ID + "b", "h"]
    assert added == [JAR_ID, JAR_ID + "b"]
    assert t.is_spacer(after["nodes"][3])


def test_place_adds_a_blank_line_on_both_sides_when_the_article_has_none():
    before = doc(para("a", "The finding."), heading("h", "Next"))
    after, added = t.place(before, {"id": "a", "type": "PARAGRAPH", "text": "The finding"}, JAR)
    assert kinds(after) == ["a", JAR_ID + "a", JAR_ID, JAR_ID + "b", "h"]
    assert added == [JAR_ID + "a", JAR_ID, JAR_ID + "b"]


def test_place_at_the_end_of_an_article():
    before = doc(heading("h", "Last"), para("a", "The end."))
    after, _ = t.place(before, {"id": "a", "type": "PARAGRAPH", "text": "The end."}, JAR)
    assert kinds(after) == ["h", "a", JAR_ID + "a", JAR_ID, JAR_ID + "b"]


def test_the_embed_has_the_frame_and_the_block():
    after, _ = t.place(doc(para("a", "x")), {"id": "a", "type": "PARAGRAPH", "text": "x"}, JAR)
    jar = next(n for n in after["nodes"] if n["id"] == JAR_ID)
    assert jar["type"] == "HTML" and jar["htmlData"]["html"] == JAR and jar["htmlData"]["source"] == "HTML"
    assert jar["htmlData"]["containerData"]["width"] == {"custom": "940"}
    assert jar["htmlData"]["containerData"]["height"] == {"custom": "525"}


def test_place_leaves_the_original_alone_and_can_be_undone():
    before = doc(para("a", "The finding."), heading("h", "Next"))
    kept = copy.deepcopy(before)
    after, added = t.place(before, {"id": "a", "type": "PARAGRAPH", "text": "The finding"}, JAR)
    assert before == kept
    assert t.without(after, added) == before
    assert t.first_difference(before, t.without(after, added)) is None


def test_an_image_without_a_caption_and_a_button_can_be_anchors():
    image = {"type": "IMAGE", "id": "img", "nodes": [], "imageData": {}}
    button = {"type": "BUTTON", "id": "btn", "buttonData": {"text": "Take the test"}}
    rich = doc(image, button, para("p", "Text"))
    assert kinds(t.place(rich, {"id": "img", "type": "IMAGE", "text": ""}, JAR)[0])[:3] == ["img", JAR_ID + "a", JAR_ID]
    assert kinds(t.place(rich, {"id": "btn", "type": "BUTTON", "text": "Take the"}, JAR)[0])[1:4] == ["btn", JAR_ID + "a", JAR_ID]


@pytest.mark.parametrize("after, html, why", [
    ({"id": "zz", "type": "PARAGRAPH", "text": "The finding"}, JAR, "no such block"),
    ({"id": "item", "type": "PARAGRAPH", "text": "Inside"}, JAR, "a block inside a list"),
    ({"id": "a", "type": "PARAGRAPH", "text": "Another sentence"}, JAR, "the block's text changed"),
    ({"id": "a", "type": "HEADING", "text": "The finding"}, JAR, "the block's kind changed"),
    ({"id": "a", "type": "PARAGRAPH", "text": ""}, JAR, "a block with text needs its text named"),
    ({"id": "a", "type": "PARAGRAPH", "text": "The finding"}, "<div>sponsor</div>", "not a tip jar"),
])
def test_place_refuses(after, html, why):
    items = {"type": "BULLETED_LIST", "id": "list", "nodes": [{"type": "LIST_ITEM", "id": "li", "nodes": [para("item", "Inside")]}]}
    with pytest.raises(t.PlacementError):
        t.place(doc(para("a", "The finding."), items), after, html)


def test_place_refuses_a_second_tip_jar_and_a_taken_id():
    anchor = {"id": "a", "type": "PARAGRAPH", "text": "x"}
    once, _ = t.place(doc(para("a", "x")), anchor, JAR)
    with pytest.raises(t.PlacementError, match="already carries"):
        t.place(once, anchor, JAR)
    with pytest.raises(t.PlacementError, match="already has a block"):
        t.place(doc(para("a", "x"), para(JAR_ID, "squatter")), anchor, JAR)


def test_first_difference_says_what_changed():
    a = doc(para("a", "one"), para("b", "two"))
    assert t.first_difference(a, copy.deepcopy(a)) is None
    assert t.first_difference(a, doc(para("a", "one"), para("b", "TWO"))) == "block 1 (PARAGRAPH, id b) changed"
    assert t.first_difference(a, doc(para("a", "one"))) == "2 blocks before, 1 after"
    assert "outside the blocks" in t.first_difference(a, {**copy.deepcopy(a), "documentStyle": {"x": 1}})


# --- a teammate's pending edits ------------------------------------------------------------------------------
def embed(height):
    return {"type": "HTML", "id": "box", "htmlData": {"html": "<div>rating</div>", "containerData": {"height": {"custom": height}}}}


def test_pending_edit_is_none_when_draft_and_live_agree():
    post = {"title": "T", "excerpt": "E", "customExcerpt": True, "richContent": doc(para("a", "x"), embed("169"))}
    assert t.pending_edit(post, copy.deepcopy(post)) is None


def test_a_re_measured_embed_height_is_not_an_edit():
    # What the Wix editor saved on "Should you steelman" on 2026-11-19: the rating box went from 169 to 173.
    post = {"title": "T", "richContent": doc(para("a", "x"), embed("169"))}
    draft = {"title": "T", "richContent": doc(para("a", "x"), embed("173")), "hasUnpublishedChanges": True}
    assert t.pending_edit(post, draft) is None


def test_an_excerpt_wix_made_from_the_text_is_not_an_edit():
    # A post with no custom excerpt shows one made from its text; its draft has no excerpt at all.
    post = {"title": "T", "excerpt": "Made by Wix from the text", "customExcerpt": False, "featured": False,
            "richContent": doc(para("a", "x"))}
    draft = {"title": "T", "richContent": doc(para("a", "x"))}
    assert t.pending_edit(post, draft) is None
    # A custom excerpt waiting in the draft is an edit, and so is a changed one.
    assert "excerpt" in t.pending_edit(post, {**draft, "excerpt": "Written by a teammate"})
    custom = {**post, "customExcerpt": True}
    assert t.pending_edit(custom, {**draft, "excerpt": "Made by Wix from the text"}) is None
    assert "excerpt" in t.pending_edit(custom, {**draft, "excerpt": "Another one"})


@pytest.mark.parametrize("change, said", [
    (lambda d: d.update(title="T2"), "title"),
    (lambda d: d.update(seoData={"tags": [1]}), "seoData"),
    (lambda d: d["richContent"]["nodes"].__setitem__(0, para("a", "rewritten")), "content"),
    (lambda d: d["richContent"]["nodes"].append(para("new", "added")), "content"),
    (lambda d: d["richContent"]["nodes"][1]["htmlData"].update(html="<div>other</div>"), "content"),
])
def test_a_real_pending_edit_is_named(change, said):
    post = {"title": "T", "seoData": {"tags": []}, "richContent": doc(para("a", "x"), embed("169"))}
    draft = copy.deepcopy(post)
    change(draft)
    assert said in t.pending_edit(post, draft)


# --- reading an article --------------------------------------------------------------------------------------
def jar_node(ref):
    return {"type": "HTML", "id": "j", "nodes": [], "htmlData": {"html": JAR.replace("tipjar_web_x_v1", ref), "source": "HTML"}}


def test_live_status_tells_the_three_cases():
    with_jar, without_jar = doc(para("a", "x"), jar_node("tipjar_web_x_v1")), doc(para("a", "x"))
    # Live and draft both hold it.
    assert t.live_status({"richContent": with_jar}, {"richContent": with_jar}, "tipjar_web_x_v1") == (True, "live with its tip jar")
    # The first placement (2026-12-24), as read on 2026-12-26: live has it, the draft an editor tab saved 1.5 hours
    # after publication does not.
    ok, note = t.live_status({"richContent": with_jar}, {"richContent": without_jar}, "tipjar_web_x_v1")
    assert ok and "its draft has none" in note
    # Gone from the live post, or another post's tip jar in its place.
    assert t.live_status({"richContent": without_jar}, {"richContent": with_jar}, "tipjar_web_x_v1")[0] is False
    other = doc(para("a", "x"), jar_node("tipjar_web_y_v1"))
    assert t.live_status({"richContent": other}, {"richContent": other}, "tipjar_web_x_v1")[0] is False


def test_outline_numbers_blocks_and_says_how_far_in_each_ends():
    # 10 words in all: 2 in the heading, 3 in the first paragraph, 5 in the last.
    rich = doc(heading("h", "Two words"), para("a", "one two three"), para("s"), para("b", "four five six seven eight"))
    lines = t.outline(rich)
    assert len(lines) == 3  # the empty paragraph is left out
    assert re.match(r"\s*0 h\s+20% H2\s+2w  Two words$", lines[0])
    assert re.match(r"\s*1 a\s+50% PARAGRAPH\s+3w  one two three$", lines[1])
    assert re.match(r"\s*3 b\s+100% PARAGRAPH\s+5w  four five six seven eight$", lines[2])


def test_apply_acts_only_on_planned_articles():
    data = {"not_articles": {"quiz-page": "the page is the quiz"}, "placements": [
        {"slug": "a", "state": "live"}, {"slug": "b", "state": "planned"}, {"slug": "c", "state": "removed"},
        {"slug": "d"}, {"slug": "quiz-page", "state": "planned"}]}
    # b is planned and d has no state yet (planned). a is done, c was taken out on purpose, the quiz page is no article.
    assert [p["slug"] for p in t.due(data)] == ["b", "d"]
    assert [p["slug"] for p in t.due(data, "d")] == ["d"]
    assert t.due(data, "c") == [] and t.due(data, "quiz-page") == []


# --- the ranking ---------------------------------------------------------------------------------------------
def test_rank_merges_case_and_trailing_slash_and_orders_by_views():
    rows = [("/post/a", 10, 8), ("/post/A", 5, 4), ("/post/b/", 12, 9), ("/post/b", 1, 1), ("/post/c", 15, 10),
            ("/post/", 100, 50), ("/post/2016/08/30/old-post", 2, 2)]
    # a: 10 + 5 = 15 views; b: 12 + 1 = 13; c: 15. Ties go in alphabetical order. The bare /post/ is no post.
    ranked = t.rank_rows(rows, 10)
    assert [(r["slug"], r["views"], r["users"]) for r in ranked] == [
        ("a", 15, 12), ("c", 15, 10), ("b", 13, 10), ("2016/08/30/old-post", 2, 2)]
    assert [r["slug"] for r in t.rank_rows(rows, 2)] == ["a", "c"]


def test_rank_gives_views_per_month_of_the_window():
    # 12,000 views in 365 days are 1,000 a month. The same 12,000 in 90 days are 12,000 * 365 / (12 * 90) = 4,055.6.
    assert t.rank_rows([("/post/a", 12000, 1)], 1)[0]["per_month"] == 1000
    assert t.rank_rows([("/post/a", 12000, 1)], 1, days=90)[0]["per_month"] == 4056
    # 17 views in a year: 17 / 12 = 1.42, shown as 1.
    assert t.rank_rows([("/post/a", 17, 1)], 1, days=365)[0]["per_month"] == 1


def test_rank_leaves_out_the_pages_that_are_not_articles():
    rows = [("/post/a-quiz", 900, 9), ("/post/A-Quiz/", 50, 1), ("/post/article-1", 300, 3), ("/post/article-2", 200, 2)]
    # The quiz page has the most views (950) and is left out in every spelling of its address.
    assert [r["slug"] for r in t.rank_rows(rows, 2, skip={"a-quiz": "a quiz, not an article"})] == ["article-1", "article-2"]
    assert [r["slug"] for r in t.rank_rows(rows, 2)] == ["a-quiz", "article-1"]


# --- the list of placements ----------------------------------------------------------------------------------
def test_the_placements_file_is_usable():
    data = t.load_placements()
    slugs = [p["slug"] for p in data["placements"]]
    assert len(slugs) == len(set(slugs))
    refs = {t.ref_for(slug, data["copy_version"]) for slug in slugs}
    assert len(refs) == len(slugs)
    for p in data["placements"]:
        assert p["state"] in ("planned", "live", "removed")
        assert set(p["after"]) == {"id", "type", "text"} and p["after"]["id"] and p["after"]["type"]
        assert len(p["why"]) > 20 and "\u2014" not in p["why"]
        if p["state"] != "planned":
            assert p["added_ids"] and p["published"]
    # A page listed as "not an article" must not carry a tip jar.
    live = {p["slug"] for p in data["placements"] if p["state"] != "removed"}
    assert not live & set(data.get("not_articles", {}))
    assert all(len(why) > 20 and "\u2014" not in why for why in data.get("not_articles", {}).values())
