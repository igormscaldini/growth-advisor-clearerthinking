"""Stripe revenue bucketing (data_layer._charge_bucket and the functions built on it).

Stripe is replaced by a fake client injected as the `stripe_client` module, so these run without
credentials. Every expected number is worked out by hand in the comments.
"""
import sys
import types
from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest

import data_layer as dl

SPONSOR_ID = next(iter(dl.MANUAL_REVENUE_CHARGE_IDS))


def charge(amount, *, id="ch_x", status="succeeded", refunded=0, description="", invoice=None, day="2026-09-01",
           intent=None):
    created = int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp()) + 3600
    return SimpleNamespace(
        id=id, amount=amount, status=status, amount_refunded=refunded, description=description,
        invoice=invoice, created=created, payment_intent=intent,
    )


class _Listing:
    def __init__(self, items):
        self._items = items

    def auto_paging_iter(self):
        return iter(self._items)


def session(intent, payment_status="paid"):
    return SimpleNamespace(id=f"cs_{intent}", payment_intent=intent, payment_status=payment_status)


def fake_stripe(monkeypatch, charges, invoices=(), tip_sessions=(), products=None):
    """`tip_sessions`: the Checkout Sessions of the tip jar's payment link. `products`: payment intent ->
    product names of the Checkout Session that produced that charge."""
    products = products or {}
    asked = []

    def list_sessions(**kw):
        asked.append(kw)
        if "payment_link" in kw:
            return _Listing(list(tip_sessions))
        intent = kw.get("payment_intent")
        return _Listing([session(intent)] if intent in products else [])

    def list_line_items(session_id, **kw):
        return _Listing([SimpleNamespace(description=name) for name in products[session_id[len("cs_"):]]])

    client = SimpleNamespace(
        Charge=SimpleNamespace(list=lambda **kw: _Listing(charges)),
        Invoice=SimpleNamespace(list=lambda **kw: _Listing(invoices)),
        checkout=SimpleNamespace(Session=SimpleNamespace(list=list_sessions, list_line_items=list_line_items)),
    )
    monkeypatch.setitem(sys.modules, "stripe_client", types.SimpleNamespace(get_client=lambda: client))
    for fn in (dl.stripe_revenue_by_category, dl.stripe_revenue_by_category_daily, dl.stripe_metrics,
               dl.stripe_tip_jar_intents, dl.stripe_other_revenue_daily):
        fn.clear()  # streamlit cache keys on the arguments only, so drop anything from earlier tests
    return asked


# --- _charge_bucket: one rule per case -------------------------------------------------------

def test_bucket_subscription_by_invoice_or_description():
    assert dl._charge_bucket(charge(2000, invoice="in_1")) == ("subscriptions", 2000)
    assert dl._charge_bucket(charge(900, description="Subscription update")) == ("subscriptions", 900)
    assert dl._charge_bucket(charge(900, description="  subscription creation")) == ("subscriptions", 900)


def test_bucket_pdf_cognitive_other_by_amount():
    assert dl._charge_bucket(charge(900)) == ("pdf", 900)
    assert dl._charge_bucket(charge(3500)) == ("cognitive", 3500)
    assert dl._charge_bucket(charge(1750)) == ("cognitive", 1750)
    assert dl._charge_bucket(charge(10000)) == ("other", 10000)
    assert dl._charge_bucket(charge(901)) == ("other", 901)


def test_bucket_is_net_of_refunds_and_skips_fully_refunded():
    assert dl._charge_bucket(charge(5000, refunded=1000)) == ("other", 4000)
    assert dl._charge_bucket(charge(900, refunded=900)) is None
    assert dl._charge_bucket(charge(900, refunded=1200)) is None


def test_bucket_skips_failed_and_sponsorship_charges():
    assert dl._charge_bucket(charge(900, status="failed")) is None
    assert dl._charge_bucket(charge(900, status="pending")) is None
    assert dl._charge_bucket(charge(150000, id=SPONSOR_ID)) is None
    # same amount, any other id: an ordinary one-off payment
    assert dl._charge_bucket(charge(150000, id="ch_not_a_sponsor")) == ("other", 150000)


def test_bucket_skips_every_payment_a_manual_line_counts():
    # sponsors and affiliate partners who paid through Stripe: booked by hand, so never here
    assert len(dl.MANUAL_REVENUE_CHARGE_IDS) >= 4
    for charge_id in dl.MANUAL_REVENUE_CHARGE_IDS:
        assert dl._charge_bucket(charge(50000, id=charge_id)) is None


def test_bucket_tip_is_told_by_its_payment_intent_not_its_amount():
    tips = frozenset({"pi_tip"})
    assert dl._charge_bucket(charge(1000, intent="pi_tip"), tips) == ("tips", 1000)
    # a $9 or a $35 tip is still a tip, not a PDF or a Cognitive Assessment sale
    assert dl._charge_bucket(charge(900, intent="pi_tip"), tips) == ("tips", 900)
    assert dl._charge_bucket(charge(3500, intent="pi_tip"), tips) == ("tips", 3500)
    assert dl._charge_bucket(charge(2500, refunded=500, intent="pi_tip"), tips) == ("tips", 2000)
    # any other payment intent, or none, keeps the amount rules
    assert dl._charge_bucket(charge(900, intent="pi_other"), tips) == ("pdf", 900)
    assert dl._charge_bucket(charge(1000), tips) == ("other", 1000)
    assert dl._charge_bucket(charge(1000, intent="pi_tip")) == ("other", 1000)  # no tip list given


def test_other_label_comes_from_the_product_and_never_repeats_it():
    label = dl._other_revenue_label
    assert label(["Make a one-time contribution"]) == "Donations (one-time contribution link)"
    assert label(["Clearer Thinking Supporter"]) == "Clearer Thinking Supporter, one-time payments"
    assert label(["Life-Changing Questions Deck"]) == "Life-Changing Questions Deck"
    assert label(["Your personalised principles poster"]) == "Personalised principles poster"
    # a sponsor or affiliate payment nobody has matched to a manual line yet gets a warning label
    assert label(["Non-Trivial Newsletter Sponsorship"]) == dl.OTHER_REVENUE_PARTNER
    assert label(["Reconstellation Affiliate Comission"]) == dl.OTHER_REVENUE_PARTNER
    # unknown products, and products named after a person, fall under one fixed label
    assert label(["someone@example.com"]) == dl.OTHER_REVENUE_UNNAMED
    assert label([]) == dl.OTHER_REVENUE_UNNAMED


def test_bucket_tolerates_missing_fields():
    bare = SimpleNamespace(id="ch_b", status="succeeded", amount=None)
    assert dl._charge_bucket(bare) is None  # amount None -> net 0 -> skipped
    bare = SimpleNamespace(id="ch_b", status="succeeded", amount=1234)
    assert dl._charge_bucket(bare) == ("other", 1234)


# --- the window and daily functions on a small hand-built ledger -----------------------------

LEDGER = [
    charge(2000, id="c1", invoice="in_1", day="2026-09-01"),                 # subs 20.00
    charge(900, id="c2", description="Subscription update", day="2026-09-01"),  # subs 9.00
    charge(900, id="c3", day="2026-09-01"),                                  # pdf 9.00
    charge(3500, id="c4", day="2026-09-02"),                                 # cognitive 35.00
    charge(1750, id="c5", day="2026-09-02"),                                 # cognitive 17.50
    charge(10000, id="c6", day="2026-09-02", intent="pi_gift1"),             # other 100.00, a donation
    charge(5000, id="c7", refunded=1000, day="2026-09-03", intent="pi_deck"),  # other 40.00, a deck
    charge(150000, id=SPONSOR_ID, day="2026-09-03"),                         # sponsorship: skipped
    charge(900, id="c8", status="failed", day="2026-09-03"),                 # failed: skipped
    charge(900, id="c9", refunded=900, day="2026-09-03"),                    # fully refunded: skipped
    charge(1000, id="c10", day="2026-09-02", intent="pi_tip1"),              # tips 10.00
    charge(900, id="c11", day="2026-09-03", intent="pi_tip2"),               # tips 9.00 (not a PDF sale)
    charge(1500, id="c12", day="2026-09-03"),                                # other 15.00, no checkout at all
    charge(2500, id="c13", day="2026-09-02", intent="pi_gift2"),             # other 25.00, a second donation
]
# The tip jar's Checkout Sessions: two paid tips, one abandoned session, one paid without an intent.
TIP_SESSIONS = [session("pi_tip1"), session("pi_tip2"), session("pi_left", "unpaid"), session(None)]
PRODUCTS = {
    "pi_gift1": ["Make a one-time contribution"],
    "pi_gift2": ["Make a one-time contribution"],
    "pi_deck": ["Life-Changing Questions Deck"],
}
# By hand: subscriptions 20 + 9; pdf 9; cognitive 35 + 17.50; tips 10 + 9; other 100 + 40 + 15 + 25.
TOTALS = {"subscriptions": 29.0, "pdf": 9.0, "cognitive": 52.5, "tips": 19.0, "other": 180.0}


def test_tip_jar_intents_are_the_paid_sessions_of_the_tip_link(monkeypatch):
    asked = fake_stripe(monkeypatch, LEDGER, tip_sessions=TIP_SESSIONS)
    assert dl.stripe_tip_jar_intents() == frozenset({"pi_tip1", "pi_tip2"})
    assert asked == [{"payment_link": dl.TIP_JAR_PAYMENT_LINK, "status": "complete", "limit": 100}]


def test_revenue_by_category_window(monkeypatch):
    fake_stripe(monkeypatch, LEDGER, tip_sessions=TIP_SESSIONS, products=PRODUCTS)
    assert dl.stripe_revenue_by_category(date(2026, 9, 1), date(2026, 9, 3)) == TOTALS


def test_revenue_by_category_without_a_tip_jar_falls_back_to_the_amount_rules(monkeypatch):
    # no tip sessions: the $10 charge is "other" and the $9 one a PDF sale, as before the tip jar
    fake_stripe(monkeypatch, LEDGER)
    out = dl.stripe_revenue_by_category(date(2026, 9, 1), date(2026, 9, 3))
    assert out == {"subscriptions": 29.0, "pdf": 18.0, "cognitive": 52.5, "tips": 0.0, "other": 190.0}


def test_revenue_by_category_daily_matches_window_and_zero_fills(monkeypatch):
    fake_stripe(monkeypatch, LEDGER, tip_sessions=TIP_SESSIONS, products=PRODUCTS)
    rows = dl.stripe_revenue_by_category_daily(date(2026, 9, 1), date(2026, 9, 4))
    zero = dict.fromkeys(dl.REVENUE_CATEGORIES, 0.0)
    assert rows == [
        {"date": "2026-09-01", **zero, "subscriptions": 29.0, "pdf": 9.0},
        {"date": "2026-09-02", **zero, "cognitive": 52.5, "tips": 10.0, "other": 125.0},
        {"date": "2026-09-03", **zero, "tips": 9.0, "other": 55.0},
        {"date": "2026-09-04", **zero},
    ]
    # the daily series sums to the window totals
    window = dl.stripe_revenue_by_category(date(2026, 9, 1), date(2026, 9, 4))
    for cat in dl.REVENUE_CATEGORIES:
        assert sum(r[cat] for r in rows) == pytest.approx(window[cat])


def test_other_revenue_daily_names_each_charge_and_adds_up_to_other(monkeypatch):
    fake_stripe(monkeypatch, LEDGER, tip_sessions=TIP_SESSIONS, products=PRODUCTS)
    rows = dl.stripe_other_revenue_daily(date(2026, 9, 1), date(2026, 9, 4))
    expected = [
        # Sep 2: the two donations, 100 + 25
        {"date": "2026-09-02", "label": "Donations (one-time contribution link)", "amount": 125.0, "count": 2},
        # Sep 3: the deck net of its $10 refund, and the charge with no Checkout Session
        {"date": "2026-09-03", "label": "Life-Changing Questions Deck", "amount": 40.0, "count": 1},
        {"date": "2026-09-03", "label": dl.OTHER_REVENUE_UNNAMED, "amount": 15.0, "count": 1},
    ]
    # oldest day first, labels in alphabetical order inside a day
    assert rows == sorted(expected, key=lambda r: (r["date"], r["label"]))
    assert sum(r["amount"] for r in rows) == pytest.approx(TOTALS["other"])
    # tips, subscriptions, PDF and Cognitive sales never show up in the breakdown
    assert sum(r["count"] for r in rows) == 4


def test_stripe_metrics_gross_excludes_sponsorship(monkeypatch):
    # succeeded charges: c1 20 + c2 9 + c3 9 + c4 35 + c5 17.5 + c6 100 + c7 50 + c9 9 + c10 10 + c11 9
    # + c12 15 + c13 25 = 308.50 gross (the $1,500 sponsorship and the failed charge are out);
    # refunds: c7 10 + c9 9 = 19.00
    fake_stripe(monkeypatch, LEDGER, tip_sessions=TIP_SESSIONS, products=PRODUCTS)
    m = dl.stripe_metrics(date(2026, 9, 1), date(2026, 9, 3))
    assert m["gross_usd"] == pytest.approx(308.50)
    assert m["refunded_usd"] == pytest.approx(19.00)
    assert m["revenue_usd"] == pytest.approx(289.50)
    by_day = {r["date"]: r["revenue"] for r in m["daily"]}
    # Sep 1: 20 + 9 + 9; Sep 2: 35 + 17.5 + 100 + 10 + 25; Sep 3: 40 + 0 + 9 + 15
    assert by_day == {"2026-09-01": pytest.approx(38.0), "2026-09-02": pytest.approx(187.5), "2026-09-03": pytest.approx(64.0)}
