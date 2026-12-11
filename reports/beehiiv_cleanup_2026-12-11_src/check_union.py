"""Is a combined beehiiv segment exactly its parts put together? (Read-only: member ids, never addresses.)

    .venv/bin/python reports/beehiiv_cleanup_2026-12-11_src/check_union.py COMBINED_ID PART_ID [PART_ID ...] [--inside SEG_ID ...]

Pulls the member ids of every segment named (`/segments/{id}/results`, a second measurement of who is in a segment, next to the engine's own count) and compares the sets: the combined segment is right only when nobody is missing from it and nobody extra is in it. `--inside` names other segments to locate (how many of their members sit in the combined segment and in each part), for example a probe of the addresses the plan holds back. Recalculate the segments first so all of them describe the same moment. Prints the counts, writes them to data/union_check.json and exits 1 when the sets differ.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent


def compare(combined: set, parts: dict) -> dict:
    """Sizes of a combined segment and its parts, and how far the two are from being the same people."""
    together = set().union(*parts.values())
    return {
        "combined": len(combined),
        "parts": {name: len(ids) for name, ids in parts.items()},
        "parts_together": len(together),
        "overlap_between_parts": sum(len(ids) for ids in parts.values()) - len(together),
        "missing_from_combined": len(together - combined),
        "extra_in_combined": len(combined - together),
        "exact": combined == together,
    }


def locate(members: set, combined: set, parts: dict) -> dict:
    """Where the members of another segment sit: in the combined segment, and in which part."""
    return {
        "members": len(members),
        "in_combined": len(members & combined),
        "in_parts": {name: len(members & ids) for name, ids in parts.items()},
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("combined")
    ap.add_argument("parts", nargs="+")
    ap.add_argument("--inside", nargs="*", default=[])
    args = ap.parse_args(argv)

    sys.path.insert(0, str(HERE))
    import fetch_overlap as fo  # here, not at the top: it loads .env and the data layer, which the tests do not need

    fo.connect()
    ids = {}
    for seg in [args.combined, *args.parts, *args.inside]:
        ids[seg] = fo.segment_ids(seg)
        print(f"{seg}: {len(ids[seg])} members", flush=True)
    parts = {seg: ids[seg] for seg in args.parts}
    out = compare(ids[args.combined], parts)
    out["inside"] = {seg: locate(ids[seg], ids[args.combined], parts) for seg in args.inside}
    (HERE / "data").mkdir(exist_ok=True)
    (HERE / "data" / "union_check.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))
    return 0 if out["exact"] else 1


if __name__ == "__main__":
    sys.exit(main())
