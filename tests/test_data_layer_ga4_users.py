"""GA4 user counts in the data layer are website visitors (ga4_client.USERS_METRIC), never totalUsers.

Why this file exists: GA4's totalUsers counts every client id that sent any event, and Igor's
email-open pixel sends one `email_open` per opened newsletter with no session, so whole-property
totalUsers was mostly opened emails (256,670 against 79,490 active users for Nov 23 to Dec 22, 2026).

GA4 is replaced by a fake client that records each request and answers from a table, so these run
without credentials. Every expected number is the one put into the fake by hand.
"""
import inspect
import re
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import data_layer as dl  # noqa: E402
import ga4_client  # noqa: E402

DAY = date(2026, 12, 15)          # a send day: 32,086 totalUsers against 3,415 active users in the real data


def row(dims, metrics):
    return SimpleNamespace(dimension_values=[SimpleNamespace(value=str(d)) for d in dims],
                           metric_values=[SimpleNamespace(value=str(m)) for m in metrics])


def names(items):
    return [i.name for i in items]


def left_out(request):
    """The event names a request's filter excludes (ga4_client.website_only)."""
    f = request.dimension_filter.not_expression.filter
    return (f.field_name, list(f.in_list_filter.values))


class FakeGA4:
    """Answers a report from `tables`: (dimension names, metric names) -> rows. Unknown reports fail loudly."""

    def __init__(self, tables):
        self.tables, self.requests = tables, []

    def run_report(self, request, **kwargs):
        self.requests.append(request)
        key = (tuple(names(request.dimensions)), tuple(names(request.metrics)))
        rows = self.tables[key]                      # KeyError here = the data layer asked for something else
        if callable(rows):
            rows = rows(request)
        return SimpleNamespace(rows=rows)


@pytest.fixture
def ga4(monkeypatch):
    def install(tables):
        fake = FakeGA4(tables)
        monkeypatch.setattr(ga4_client, "get_client", lambda: fake)
        monkeypatch.setattr(ga4_client, "property_path", lambda: "properties/1")
        for fn in (dl.ga4_audience_metrics, dl.ga4_daily_users, dl.ga4_daily_users_and_events):
            fn.clear()                               # st.cache_data would hand back another test's answer
        return fake
    return install


def test_users_means_active_users_and_email_opens_are_not_visits():
    assert ga4_client.USERS_METRIC == "activeUsers"
    assert ga4_client.NON_VISIT_EVENTS == ("email_open",)
    assert left_out(SimpleNamespace(dimension_filter=ga4_client.website_only())) == ("eventName", ["email_open"])


def test_audience_metrics_ask_for_website_users(ga4):
    def event_rows(request):
        wanted = request.dimension_filter.filter.string_filter.value
        return [row([wanted], [{"Viewed Privacy Policy": 1200, "Submitted Email": 400}[wanted]])]

    fake = ga4({
        ((), ("activeUsers", "sessions", "screenPageViews")): [row([], [3415, 3919, 8100])],
        (("eventName",), ("eventCount",)): event_rows,
    })
    assert dl.ga4_audience_metrics(DAY, DAY) == {
        "users": 3415, "sessions": 3919, "pageviews": 8100, "modules_started": 1200, "modules_finished": 400}
    # the first request is the top line, and it never asks for totalUsers
    assert names(fake.requests[0].metrics) == ["activeUsers", "sessions", "screenPageViews"]
    assert left_out(fake.requests[0]) == ("eventName", ["email_open"])     # and never counts an opened email
    assert all("totalUsers" not in names(r.metrics) for r in fake.requests)


def test_audience_metrics_with_no_rows_are_zero(ga4):
    ga4({((), ("activeUsers", "sessions", "screenPageViews")): [], (("eventName",), ("eventCount",)): []})
    assert dl.ga4_audience_metrics(date(2026, 1, 1), date(2026, 1, 1)) == {
        "users": 0, "sessions": 0, "pageviews": 0, "modules_started": 0, "modules_finished": 0}


def test_daily_users_ask_for_website_users(ga4):
    fake = ga4({(("date",), ("activeUsers",)): [row(["20261214"], [2900]), row(["20261215"], [3415])]})
    assert dl.ga4_daily_users(date(2026, 12, 14), DAY) == [
        {"date": "2026-12-14", "users": 2900}, {"date": "2026-12-15", "users": 3415}]
    assert [names(r.metrics) for r in fake.requests] == [["activeUsers"]]
    assert left_out(fake.requests[0]) == ("eventName", ["email_open"])


def test_daily_users_and_events_ask_for_website_users(ga4):
    fake = ga4({
        (("date",), ("activeUsers",)): [row(["20261215"], [3415])],
        (("date", "eventName"), ("eventCount",)): [
            row(["20261215", "first_visit"], [3308]), row(["20261215", "Viewed Privacy Policy"], [1200]),
            row(["20261215", "Accepted Privacy Policy"], [700]), row(["20261215", "Submitted Email"], [400]),
            row(["20261216", "Submitted Email"], [5]),          # a day with events and no users row
        ],
    })
    assert dl.ga4_daily_users_and_events(DAY, date(2026, 12, 16)) == [
        {"date": "2026-12-15", "users": 3415, "first_visit": 3308, "modules_started": 1200,
         "accepted_privacy": 700, "modules_finished": 400},
        {"date": "2026-12-16", "users": 0, "first_visit": 0, "modules_started": 0,
         "accepted_privacy": 0, "modules_finished": 5},
    ]
    assert names(fake.requests[0].metrics) == ["activeUsers"]
    assert left_out(fake.requests[0]) == ("eventName", ["email_open"])


def test_total_users_is_requested_only_where_a_real_page_is_required():
    """A guard against the bug coming back: the scripts at the repository root ask GA4 for totalUsers in
    exactly one place, the Flow query, whose filter always requires a real landing page."""
    asked = {p.name: len(re.findall(r'Metric\(name="totalUsers"\)', p.read_text())) for p in ROOT.glob("*.py")}
    assert {name: n for name, n in asked.items() if n} == {"data_layer.py": 1}
    flow_query = inspect.getsource(dl._ga4_flow_report)
    assert 'Metric(name="totalUsers")' in flow_query and "to_ga4_filter(page_expr)" in flow_query
    # and every Flow page rule starts from flow_model.WEB (a path that begins with "/")
    import flow_model
    assert all(expr[0] == "and" and expr[1][0] == flow_model.WEB for expr in flow_model.PAGE_CATEGORIES.values())
