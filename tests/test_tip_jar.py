"""Guards the tip jar, which exists twice: a Wix "HTML code" embed (wix/tip_jar_web.html) and a beehiiv
HTML Snippet (newsletter_snippets/tip_jar_newsletter.html).

The two carry the same copy, amounts and Stripe Payment Link, so these tests keep them in step, check what
each platform requires (beehiiv strips style and script tags; a Wix embed is a frame, so links must open a
new tab), and run the web block's amount logic in node on cases worked out by hand.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = (ROOT / "wix" / "tip_jar_web.html").read_text(encoding="utf-8")
EMAIL = (ROOT / "newsletter_snippets" / "tip_jar_newsletter.html").read_text(encoding="utf-8")
LINK = "https://buy.stripe.com/cNibJ00w343p1jTgX1ak00E"
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node is not installed")


def _without_comments(markup):
    return re.sub(r"<!--[\s\S]*?-->", "", markup)


WEB_BODY, EMAIL_BODY = _without_comments(WEB), _without_comments(EMAIL)
WEB_REF = re.search(r"var REF = '([^']*)';", WEB).group(1)
EMAIL_REFS = set(re.findall(r"client_reference_id=([^\"&]+)", EMAIL_BODY))


def test_both_blocks_carry_the_same_heading_and_description():
    title = re.search(r'<h2 class="tj-title">(.*?)</h2>', WEB_BODY).group(1)
    description = re.search(r'<p class="tj-desc">(.*?)</p>', WEB_BODY).group(1)
    assert len(description) > 100
    assert f">{title}</td>" in EMAIL_BODY
    assert f">{description}</td>" in EMAIL_BODY


def test_no_em_dash_anywhere():
    assert "\u2014" not in WEB and "\u2014" not in EMAIL


def test_email_block_survives_beehiiv():
    # beehiiv's HTML Snippet drops style and script tags, so the block may only use inline styles.
    assert "<style" not in EMAIL_BODY.lower()
    assert "<script" not in EMAIL_BODY.lower()
    assert 'class="' not in EMAIL_BODY


def test_every_payment_link_is_the_tip_jar_link():
    for source in (WEB_BODY, EMAIL_BODY):
        links = re.findall(r"https://buy\.stripe\.com/[A-Za-z0-9]+", source)
        assert links and set(links) == {LINK}


def test_email_buttons_send_the_amount_they_show():
    buttons = re.findall(r'<a href="([^"]+)"[^>]*>([^<]+)</a>', EMAIL_BODY)
    assert [label for _, label in buttons] == ["$5", "$10", "$25", "Other amount"]
    for href, label in buttons:
        cents = re.search(r"__prefilled_amount=(\d+)", href)
        if label == "Other amount":
            assert cents is None  # Stripe then opens at the link's own default amount
        else:
            assert int(cents.group(1)) == int(label.lstrip("$")) * 100
        assert href.startswith(LINK + "?")


def test_web_buttons_send_the_amount_they_show():
    buttons = re.findall(r'data-cents="([^"]+)" aria-pressed="(true|false)">([^<]+)</button>', WEB_BODY)
    assert [label for _, _, label in buttons] == ["$5", "$10", "$25", "Other amount"]
    for cents, _, label in buttons[:3]:
        assert int(cents) == int(label.lstrip("$")) * 100
    assert buttons[3][0] == "other"
    preselected = [cents for cents, pressed, _ in buttons if pressed == "true"]
    assert preselected == ["1000"]
    # The amount the page starts on is written in three places: the pressed button, the script and the link.
    assert "var selected = '1000';" in WEB_BODY
    assert f'href="{LINK}?__prefilled_amount=1000"' in WEB_BODY


def test_links_open_in_a_new_tab():
    for source in (WEB_BODY, EMAIL_BODY):
        anchors = re.findall(r"<a [^>]*>", source)
        assert anchors and all('target="_blank"' in a for a in anchors)


def test_reference_ids_are_valid_and_name_the_same_placement():
    # Stripe drops a client_reference_id that is not letters, digits, dashes or underscores (up to 200).
    assert len(EMAIL_REFS) == 1
    email_ref = EMAIL_REFS.pop()
    for ref in (WEB_REF, email_ref):
        assert re.fullmatch(r"[A-Za-z0-9_-]{1,200}", ref)
    assert WEB_REF.startswith("tipjar_web_") and email_ref.startswith("tipjar_nl_")
    assert WEB_REF[len("tipjar_web_"):] == email_ref[len("tipjar_nl_"):]
    assert EMAIL_BODY.count(f"client_reference_id={email_ref}") == 4


# The script of the web block, run in node against a page that has no elements: enough to reach the three
# pure functions it exposes as window.ctTipJar.
_HARNESS = r"""
const source = require('fs').readFileSync(process.argv[2], 'utf8');
const script = source.match(/<script>([\s\S]*?)<\/script>/)[1];
const element = () => ({
  value: '', className: '', textContent: '', href: '',
  setAttribute() {}, getAttribute() { return null; }, addEventListener() {}, focus() {}, click() {},
});
const elements = {};
global.window = { addEventListener() {}, innerHeight: 600 };
global.document = {
  documentElement: { scrollHeight: 500 },
  querySelectorAll() { return []; },
  querySelector() { return element(); },
  getElementById(id) { return elements[id] || (elements[id] = element()); },
};
global.screen = { width: 1440, height: 900 };
eval(script);
const jar = global.window.ctTipJar;
const cases = JSON.parse(process.argv[3]);
console.log(JSON.stringify({
  cents: cases.map((text) => jar.toCents(text)),
  labels: [700, 750, 1250, 100000].map((c) => jar.label(c)),
  url: jar.payUrl(700),
}));
"""

# Typed amount -> cents, each worked out by hand. The block accepts $1 to $10,000 with at most two decimals.
TYPED = {
    "12": 1200,
    "$12.50": 1250,
    " 7 ": 700,
    "1,000": 100000,
    "1": 100,  # the lowest amount accepted
    "10000": 1000000,  # the highest
    "1.15": 115,  # 1.15 * 100 is 114.99999999999999 in floating point
    "19.99": 1999,
    "0.99": None,  # under $1
    "10000.01": None,  # over $10,000
    "12.345": None,  # three decimals
    "abc": None,
    "": None,
    "-5": None,
    "1e3": None,
}


@needs_node
def test_typed_amounts_become_the_right_cents(tmp_path):
    harness = tmp_path / "harness.js"
    harness.write_text(_HARNESS, encoding="utf-8")
    run = subprocess.run(
        [NODE, str(harness), str(ROOT / "wix" / "tip_jar_web.html"), json.dumps(list(TYPED))],
        capture_output=True, text=True, timeout=60,
    )
    assert run.returncode == 0, run.stderr
    out = json.loads(run.stdout)
    assert dict(zip(TYPED, out["cents"])) == TYPED
    assert out["labels"] == ["$7", "$7.50", "$12.50", "$1000"]
    assert out["url"] == f"{LINK}?__prefilled_amount=700&client_reference_id={WEB_REF}"
