"""Engaged subscribers on the dashboard: data_layer.beehiiv_engaged_readers reads the member count of
one beehiiv segment, found by name (ENGAGED_SEGMENT, Igor's definition of 2027-01-01: two or more
opens in 60 days). beehiiv is replaced by a fake `_beehiiv_get`, so these run without credentials.
"""
from types import SimpleNamespace

import pytest

import data_layer as dl

OTHER = {"name": "Engaged Reades - Open > 40%", "total_results": 133383, "last_calculated": 1793864786}
OURS = {"name": dl.ENGAGED_SEGMENT, "total_results": 206437, "last_calculated": 1798815194}


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    dl.beehiiv_engaged_readers.clear()      # st.cache_data would hand back another test's answer
    monkeypatch.setenv("BEEHIIV_API_KEY", "key")
    monkeypatch.setenv("BEEHIIV_PUB_CLEARER_THINKING", "pub_x")
    yield
    dl.beehiiv_engaged_readers.clear()


def pages(monkeypatch, *responses):
    """Serve `responses` (status, body) for pages 1, 2, ... and record the pages asked for."""
    asked = []

    def fake_get(url, headers=None, params=None, **kwargs):
        asked.append((url, params["page"]))
        status, body = responses[params["page"] - 1]
        return SimpleNamespace(status_code=status, json=lambda: body)

    monkeypatch.setattr(dl, "_beehiiv_get", fake_get)
    return asked


def test_segment_row_by_hand():
    assert dl.engaged_segment_row([OTHER, OURS]) == {
        "engaged": 206437, "segment_name": dl.ENGAGED_SEGMENT, "last_calculated": 1798815194, "error": None}
    # the former segment alone is not a match, nor is an empty page
    assert dl.engaged_segment_row([OTHER]) is None
    assert dl.engaged_segment_row([]) is None
    # case and outer spaces are ignored; a segment beehiiv has not counted yet reads 0
    loose = {"name": f"  {dl.ENGAGED_SEGMENT.upper()} ", "total_results": None}
    assert dl.engaged_segment_row([loose]) == {
        "engaged": 0, "segment_name": loose["name"], "last_calculated": None, "error": None}
    assert dl.engaged_segment_row([{"name": None}, {"name": "abc", "total_results": 5}], name="ABC")["engaged"] == 5


def test_the_name_is_the_segment_created_in_beehiiv():
    assert dl.ENGAGED_SEGMENT == "Engaged subscribers: 2+ opens in 60 days"


def test_found_on_the_second_page(monkeypatch):
    asked = pages(monkeypatch, (200, {"data": [OTHER], "total_pages": 2}), (200, {"data": [OURS], "total_pages": 2}))
    out = dl.beehiiv_engaged_readers()
    assert out["engaged"] == 206437 and out["error"] is None and out["last_calculated"] == 1798815194
    assert [page for _, page in asked] == [1, 2]
    assert asked[0][0].endswith("/publications/pub_x/segments")


def test_a_missing_segment_is_an_error_not_a_zero_that_looks_real(monkeypatch):
    pages(monkeypatch, (200, {"data": [OTHER], "total_pages": 1}))
    out = dl.beehiiv_engaged_readers()
    assert out["engaged"] == 0 and dl.ENGAGED_SEGMENT in out["error"]


def test_a_failed_call_is_an_error(monkeypatch):
    pages(monkeypatch, (500, {}))
    assert dl.beehiiv_engaged_readers() == {"engaged": 0, "segment_name": None, "error": "HTTP 500"}


def test_without_credentials(monkeypatch):
    monkeypatch.setenv("BEEHIIV_API_KEY", "")
    assert dl.beehiiv_engaged_readers()["error"] == "BEEHIIV_API_KEY missing"
