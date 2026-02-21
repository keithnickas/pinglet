from __future__ import annotations

import time
import traceback

from app.db import get_urls_missing_description, update_job_description
from app.collectors.details import fetch_description_from_url


def backfill(limit: int = 200, sleep_s: float = 0.35) -> dict:
    urls = get_urls_missing_description(limit=limit)
    updated = 0
    failed = 0

    for i, url in enumerate(urls, start=1):
        try:
            desc = fetch_description_from_url(url)
            if desc and len(desc.strip()) >= 200:
                update_job_description(url, desc)
                updated += 1
                print(f"[{i}/{len(urls)}] updated {url} ({len(desc)} chars)")
            else:
                # don't overwrite with junk
                failed += 1
                print(f"[{i}/{len(urls)}] skipped (too short) {url}")
        except Exception as e:
            failed += 1
            print(f"[{i}/{len(urls)}] FAILED {url}: {e}")
            # Uncomment if you want full stack:
            # traceback.print_exc()

        time.sleep(sleep_s)

    return {"scanned": len(urls), "updated": updated, "failed": failed}


if __name__ == "__main__":
    out = backfill(limit=500, sleep_s=0.35)
    print(out)
