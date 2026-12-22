"""beehiiv_walk: the fast walk of subscription records by creation date. No network."""
import base64
import json

import beehiiv_walk as W


def test_forge_cursor_is_the_cursor_beehiiv_hands_out():
    cursor = W.forge_cursor(1796083200)   # 2026-12-01 00:00:00 UTC
    padded = cursor + "=" * (-len(cursor) % 4)
    assert json.loads(base64.urlsafe_b64decode(padded)) == {"value": "2026-12-01T00:00:00.000000Z", "type": "time"}
    assert "=" not in cursor


def test_created_ts_reads_both_forms():
    assert W.created_ts({"created": 1796083200}) == 1796083200
    assert W.created_ts({"created": "2026-12-01T00:00:00Z"}) == 1796083200
    assert W.created_ts({"created": "not a date"}) is None
    assert W.created_ts({}) is None


def test_slim_keeps_what_an_analysis_needs_and_no_personal_field():
    sub = {"id": "sub_1", "email": "someone@example.com", "status": "active", "created": 1796083200,
           "utm_source": "google", "utm_medium": "cpc", "utm_channel": "api", "utm_campaign": "",
           "stats": {"total_sent": 5, "total_received": 4, "total_unique_opened": 2, "total_unique_clicked": None},
           "custom_fields": [{"name": "Tools Tried (Pipe-Separated)", "value": "Rationality Test"},
                             {"name": "First Name", "value": "Ada"}, {"name": "Work Email", "value": "a@b.c"},
                             {"name": "Leaf", "value": False}, {"name": "One Helpful Idea", "value": True},
                             {"name": "Empty", "value": ""}]}
    row = W.slim(sub)
    assert "email" not in row
    assert row["st"] == [5, 4, 2, 0]
    assert row["cf"] == {"Tools Tried (Pipe-Separated)": "Rationality Test", "One Helpful Idea": True}
    assert (row["id"], row["status"], row["created"], row["utm_medium"]) == ("sub_1", "active", 1796083200, "cpc")
    assert W.slim({"id": "sub_2"})["st"] == [0, 0, 0, 0]


def test_day_segments_tile_the_range_without_gap_or_overlap():
    segs = W.day_segments(0, 2 * W.DAY + 9)
    assert segs == [(0, W.DAY - 1), (W.DAY, 2 * W.DAY - 1), (2 * W.DAY, 2 * W.DAY + 9)]
    assert W.day_segments(10, 10) == [(10, 10)]
    assert W.day_segments(10, 9) == []
    six_hours = W.day_segments(0, W.DAY - 1, 6 * 3600)
    assert len(six_hours) == 4 and six_hours[0] == (0, 21599) and six_hours[-1][1] == W.DAY - 1
    assert all(a[1] + 1 == b[0] for a, b in zip(six_hours, six_hours[1:]))


def test_dedupe_keeps_the_first_of_each_id():
    rows = [{"id": "a", "n": 1}, {"id": "b", "n": 2}, {"id": "a", "n": 3}]
    assert W.dedupe(rows) == [{"id": "a", "n": 1}, {"id": "b", "n": 2}]


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def raise_for_status(self):
        pass

    def json(self):
        return self.body


def test_walk_segment_pages_until_it_leaves_the_segment(monkeypatch):
    monkeypatch.setattr(W, "wait_for_slot", lambda *a, **k: None)
    pages = [
        {"data": [{"id": "s1", "created": 199}, {"id": "s2", "created": 150}], "has_more": True, "next_cursor": "c2"},
        {"data": [{"id": "s3", "created": 100}, {"id": "s4", "created": 99}], "has_more": True, "next_cursor": "c3"},
        {"data": [{"id": "s5", "created": 50}], "has_more": False, "next_cursor": ""},
    ]
    cursors = []

    def get_page(url, headers=None, timeout=None, params=None):
        cursors.append(dict(params)["cursor"])
        return FakeResponse(pages[len(cursors) - 1])

    rows = W.walk_segment(100, 199, "https://example.invalid", {}, get_page=get_page)
    assert [r["id"] for r in rows] == ["s1", "s2", "s3"]          # 99 is older than the segment
    assert cursors == [W.forge_cursor(200), "c2"]                # it stopped once a page went past the lower edge


def test_walk_segment_stops_on_an_empty_page(monkeypatch):
    monkeypatch.setattr(W, "wait_for_slot", lambda *a, **k: None)
    calls = []

    def get_page(url, headers=None, timeout=None, params=None):
        calls.append(1)
        return FakeResponse({"data": [], "has_more": False})

    assert W.walk_segment(100, 199, "https://example.invalid", {}, get_page=get_page) == []
    assert len(calls) == 1
