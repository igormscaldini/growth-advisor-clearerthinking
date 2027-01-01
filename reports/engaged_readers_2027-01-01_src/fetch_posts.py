"""Every beehiiv send of Clearer Thinking with its stats, saved to the ignored data/ folder.

    .venv/bin/python reports/engaged_readers_2027-01-01_src/fetch_posts.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

import local_ipv4  # noqa: E402

local_ipv4.force_ipv4()
from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")
import data_layer as dl  # noqa: E402


def main() -> None:
    headers = {"Authorization": f"Bearer {os.environ['BEEHIIV_API_KEY'].strip()}", "Accept": "application/json"}
    pub = os.environ["BEEHIIV_PUB_CLEARER_THINKING"].strip()
    posts, page = [], 1
    while True:
        r = dl._beehiiv_get(f"{dl.BEEHIIV_BASE}/publications/{pub}/posts", headers=headers,
                            params={"page": page, "limit": 100, "expand[]": "stats", "status": "confirmed"})
        r.raise_for_status()
        body = r.json()
        posts += body.get("data", [])
        if page >= body.get("total_pages", 1):
            break
        page += 1
    keep = [{"id": p["id"], "title": p.get("title"), "subject_line": p.get("subject_line"), "publish_date": p.get("publish_date"),
             "audience": p.get("audience"), "platform": p.get("platform"), "stats": (p.get("stats") or {}).get("email") or {}}
            for p in posts]
    (HERE / "data" / "posts.json").write_text(json.dumps(keep, indent=1))
    print(len(keep), "posts saved")


if __name__ == "__main__":
    main()
