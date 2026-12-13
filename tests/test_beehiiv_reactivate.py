"""Pure parts of reports/beehiiv_cleanup_2026-12-11_src/reactivate_segment.py: batching, resume, the summary."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "reports" / "beehiiv_cleanup_2026-12-11_src"))

import reactivate_segment as rs  # noqa: E402


def test_chunks_cover_every_id_once_in_order():
    ids = [f"sub_{i}" for i in range(2503)]
    parts = rs.chunks(ids, 1000)
    assert [len(p) for p in parts] == [1000, 1000, 503]
    assert [i for p in parts for i in p] == ids


def test_chunks_edge_cases():
    assert rs.chunks([], 1000) == []
    assert rs.chunks(["a"], 1000) == [["a"]]
    assert rs.chunks(["a", "b"], 2) == [["a", "b"]]


def test_pending_batches_skips_what_was_submitted():
    assert rs.pending_batches(3, []) == [0, 1, 2]
    ledger = [{"index": 0, "n": 1000, "job_id": "j0"}, {"index": 2, "n": 503, "job_id": "j2"}]
    assert rs.pending_batches(3, ledger) == [1]


def test_pending_batches_resubmits_a_batch_without_a_job_id():
    assert rs.pending_batches(2, [{"index": 0, "n": 1000, "job_id": None}]) == [0, 1]


def test_summarize_counts_skips_by_reason():
    ledger = [
        {"index": 0, "n": 1000, "job_id": "j0", "state": "complete",
         "error_log": [{"subscription_id": "sub_1", "reason": "reader opted out"},
                       {"subscription_id": "sub_2", "reason": "reader opted out"}]},
        {"index": 1, "n": 503, "job_id": "j1", "state": "complete", "error_log": []},
        {"index": 2, "n": 10, "job_id": "j2", "state": "submitted"},
    ]
    out = rs.summarize(ledger, 1513)
    assert out == {"total": 1513, "submitted": 1513, "skipped": 2,
                   "skipped_by_reason": {"reader opted out": 2}, "jobs_open": 1, "jobs_failed": 0}


def test_summarize_reads_string_log_entries_and_failed_jobs():
    ledger = [{"index": 0, "n": 3, "job_id": "j0", "state": "failed", "error_log": ["sub_9: spam complaint"]}]
    out = rs.summarize(ledger, 3)
    assert out["skipped_by_reason"] == {"spam complaint": 1}
    assert out["jobs_failed"] == 1 and out["jobs_open"] == 0
